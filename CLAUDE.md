# Retro Agent — Claude Code Instructions

## Work in a Worktree, Land on `master` at Every Checkpoint (REQUIRED)

**Do the work in a worktree; when it is stable and tested, commit and push it to
`master`. Do not ask first.** Several sessions run against this repo at once
(the DOS game-launcher session lives in `.claude/worktrees/dosgame-stability`),
so the worktree is what keeps you from fighting over one working tree — and the
push to `master` is what stops verified work rotting on a branch nobody merges.

**1. Take a worktree before you start.**
```bash
git worktree list                                        # who else is live?
git worktree add .claude/worktrees/<topic> -b worktree-<topic> origin/master
```
Do all editing, building and testing there. It leaves the main tree alone, lets
another session keep working, and makes a bad experiment trivial to throw away.
*Exception:* a trivial one-file edit (a doc line, a typo) can go straight in the
main tree if it is free — don't build ceremony around a one-liner.

**2. Test in the worktree before you call it a checkpoint.** `bash tests/run_all.sh`
green, or the fix verified on the hardware, or at minimum the thing you changed
exercised once doing what it should. A perfect suite isn't required; an untested
guess is not a checkpoint.

**3. At each checkpoint, land it on `master` and push:**
```bash
git fetch origin
git rebase origin/master        # keep it a fast-forward
bash tests/run_all.sh           # re-verify AFTER the rebase
git push origin HEAD:master     # land it - do not leave it on the topic branch
```
Then when the topic is finished: `git worktree remove .claude/worktrees/<topic>`
and `git branch -d worktree-<topic>`. Batch trivial follow-ups into the next
checkpoint rather than committing every keystroke, but **never end a session with
verified work uncommitted or unpushed** — a commit that isn't pushed is still
only on one machine.

**Commit and push at REGULAR INTERVALS, not only at the end (user directive,
2026-09-30).** Push after every step that is verified - a fix proven on
hardware, a batch of evidence, a test added, a doc corrected - and at least
every 30-60 minutes of active work, even mid-investigation (evidence and
findings first; they are the part that cannot be regenerated). A host crash, a
power cut or a frozen fleet box can end a session at any moment - all three
happened on 2026-09-29/30 - and work that is not pushed exists on one disk.
Sibling repos and forks (`retro-3dfx`, `retro3dfx-gl`, `retro3dfx-glide`)
follow the same rule: push the fork branch the moment a build from it is
deployed to a box.

**Guardrails, all of which have bitten here:**
- **Stage explicit paths.** `git add <paths>`, never `git add -A` — it sweeps up
  another session's in-progress work.
- **Never commit a whole-file line-ending (CRLF) churn.** Check
  `git diff --ignore-cr-at-eol --stat` before staging a file you didn't rewrite.
- **Never switch a branch another session has checked out** to satisfy this rule.
- **Shared index files still collide even across worktrees** — `tests/README.md`,
  `tests/run_all.sh` and this file are the usual casualties. Before editing one,
  `git -C <their-worktree> status --short` to see if it's already modified there;
  if it is, append in a distinct region and say so in the commit message.
- **If the push is rejected** as non-fast-forward, `git fetch && git rebase
  origin/master` and re-run the tests. If the *main* tree is too dirty to rebase,
  build the commit in a throwaway worktree off `origin/master` and push from
  there — never stash hundreds of someone else's files to land a small change.

The sibling repos (`retro-3dfx`, `nsc-assistant`) carry the same rule.

## Don't Stop With Unfinished Work (REQUIRED)

**Do not stop or hand back while there is unfinished work in scope.** If a task is
blocked, find another route to complete it (a different mechanism, a workaround, a
prerequisite fix) rather than declaring it blocked and stopping. Keep working
through the task list until everything the user asked for is actually done and
verified — only pause when genuinely blocked on something that requires the user
(a decision only they can make, a physical action, missing credentials). When a box
reboot or long operation is in flight, wait for it and continue; don't end the turn
early. Persist through multi-step, multi-reboot efforts to completion.

## Fleet Auto-Login (agent must survive reboots) (REQUIRED)

Every connected fleet box is configured for **Windows XP auto-login** so that after
any reboot it logs straight into the console session and the retro agent (an
`HKLM\...\Run` value `RetroAgent`) restarts automatically — no keyboard needed.
Keep this intact on every box; when you add or re-image a machine, apply the same.
Full doc: [`docs/fleet-auto-login.md`](docs/fleet-auto-login.md).

**Config (per box), in `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon`:**
- `AutoAdminLogon` = `1`
- `ForceAutoLogon` = `1` (re-applies auto-login even after a manual logoff — the "fully enabled" bit)
- `DefaultUserName` = the box's **real console account** (MUST match an existing local account)
- `DefaultDomainName` = the box **hostname** (local account)
- `DefaultPassword` = `password` (fleet convention; plaintext, as XP auto-login requires)
- plus `HKLM\Software\Microsoft\Windows\CurrentVersion\Run\RetroAgent` = the agent exe.

**Convention:** the console account's Windows password is **`password`** on every box.
(Re)apply with `net user <account> password` **and** the five Winlogon values together
so the account password and `DefaultPassword` always match — that's what prevents a lockout.

**Per-box console accounts (2026-07):** .124/NSC-C543575F526=Administrator (re-imaged; read back
2026-09-28 with AutoAdminLogon=1, ForceAutoLogon=1 - the old ADMIN=voidsstr entry is gone) ·
.143/1GHZ (Voodoo5, untouched during driver session) · .123/2004-XP=Administrator ·
.240/USER-41EA3B3330=User · .145/DELL2-PC=dell2 (Windows 7 x64; replaced the old DELL/voidsstr box - auto-login and the RetroAgent Run key applied 2026-11-23) ·
.195/ADMIN-PC=admin (Windows 7; was .246 until DHCP moved it during the 2026-09-26
network re-cabling; read back 2026-09-28: `AutoAdminLogon`=1, `ForceAutoLogon`=1,
`DefaultDomainName`=ADMIN-PC; `admin` is real - the box's own 1074 events name `admin-PC\admin`).

**Gotchas (hard-won):**
- `DefaultUserName` MUST be a real local account — set it from `echo %USERNAME%` (the
  actual console user), never an assumed name. Several boxes had a stale
  `DefaultUserName=admin` that doesn't exist → auto-login silently fails and the box
  won't come back after reboot.
- **Never set `DefaultPassword` without also `net user`-ing the account to the same
  value**, or the next reboot locks the box out (agent won't start → unreachable).
- The loopback test (`net use \\127.0.0.1\IPC$ /user:host\user password`) gives **false
  negatives** on XP (network-access policy) — a failure there does NOT mean the console
  password is wrong.

## CHECK ACTIVATION BEFORE YOU REBOOT A BOX (REQUIRED)

**An unactivated XP box is fine while it is logged in and unreachable the moment
it restarts.** When the activation grace expires, Windows blocks logon entirely
— so the console session never starts, the `HKLM\...\Run\RetroAgent` value
never fires, and the machine comes back with networking up (445/139/135 open)
and **the agent dead** (9898/9899/9897 refused). It looks like a failed boot; it
is a locked activation screen.

This happened to **.171** on 2026-08-29 while finishing a Daemon Tools install:
auto-login was verified correct *before* the reboot, `safe-reboot.py` armed the
PXE hold so the box was not re-imaged, and it still came back unreachable. The
box had been flagged weeks earlier as "not activated, `wpabaln.exe` runs at
logon, not blocking yet" — those two facts were never connected.

**So, before rebooting any box:**
1. **Check activation** — `LICSTATUS` (read-only, like `slmgr /xpr`). If it is
   unactivated or in grace, resolve that FIRST or accept you may need a keyboard.
2. Be especially careful when the reboot is to finish a **driver-class install**
   (a virtual SCSI bus, a display driver) — that is a reboot you chose, and it
   can be deferred.
3. Note that a network logon failure tells you **nothing** about the console
   password: XP Pro in a workgroup defaults to ForceGuest, so
   `NT_STATUS_LOGON_FAILURE` over SMB is expected even when the password is
   right. Do not start guessing credentials.

### A dead CMOS battery during SETUP spends the whole grace (2026-09-26, agent 1.85.2)

**A freshly imaged box can be one reboot from the lockout on day one.** The
Dell Dimension 4600 (`.110`) was PXE-installed with its CMOS clock reading
**2004-02-21**, so XP recorded the install — and started its 30-day grace — in
2004 (`wmic os get InstallDate` → `20040221…`). At first logon the agent's
`clockfix` saw a year before 2024 and set the clock from the NAS to 2026: WMI
then read **`ActivationRequired=1, RemainingGracePeriod=0`**. LICSTATUS's
Winlogon flag said "not present" throughout. `safe-reboot.py` refused only
because `wpabaln.exe` happened to be running.

- **1.85.2: `clockfix` asks Windows first** (`agent/shared/clockguard.h`): on
  XP/2003 it moves the clock only if the box is activated or the jump fits inside
  the remaining grace, and otherwise leaves it wrong **loudly** (a banner in the
  log, `REFUSED …` in `HKLM\Software\RetroAgent\ClockFixed`). Unknown state →
  refuse. Once the box is activated, the next agent start corrects the clock.
- **Windows' own verdict is the one to trust:**
  `wmic path Win32_WindowsProductActivation get /value` (read-only) — or
  LICSTATUS's new **`wpa`** entry (`observed` = `required`/`activated`,
  `grace_days`). `safe-reboot.py` now reads it (LICSTATUS on 1.85.2+, `wmic`
  through `EXEC` on older agents) and refuses on `ActivationRequired=1` with the
  days left in the message.
- **A still-logged-in box can be activated with no keyboard.** On XP SP3 the WMI
  class's methods are `GetInstallationID` and **`ActivateOffline(ConfirmationID)`**
  — *not* `SetConfirmationID`, which the docs name and this build does not have;
  and `wmic … call` cannot reach an instance method, so drive it from a VBScript
  under `cscript`. The Confirmation ID comes from the private `xp-activation`
  skill, which has the full procedure. It is the operator's decision — ask.
  The Dell was activated this way (`ActivationRequired=0`, verified across a
  reboot).

**Recovering a locked box** (needs someone at the screen — once the lockout is
up there is no remote path): the activation lockout itself offers **Yes → "telephone a customer
service representative" → any country**, which displays the 54-digit
Installation ID. Microsoft retired the XP activation servers, internet *and*
phone, so the Confirmation ID is generated offline with the **`xp-activation`
skill** in the private `retro-agent-private` repo
(`scripts/xp-activation/xpcid`). It computes the same value the phone system
used to read back, patches nothing, and only works for IDs the hardware itself
produces. Safe Mode (F8) also allows a login to run `msoobe.exe /a`.

## Findings Log & Documentation Upkeep (REQUIRED)

**Keep a running findings log and keep docs current.** As you uncover any important,
hard-won finding (a gotcha, a root cause, a working method, a dead end that cost
time), immediately append it to the findings log
`/home/voidsstr/development/retro-3dfx/FINDINGS.md` (newest-first within its section;
this is the quick "don't forget this" index — detailed narratives go in the relevant
plan/design doc). **After every key milestone**, also update the affected
documentation (e.g. `retro-3dfx/D3D-DRIVER-PLAN.md`, skill `SKILL.md` files, the
memory files) so they reflect reality. Do this proactively, not only when asked.

## Dev Host Issues Log — read it, then UPDATE it (REQUIRED)

**[`docs/host-issues-log.md`](docs/host-issues-log.md) is the record of every
crash, hang, power loss and GPU fault on the dev host (192.168.1.132), and of
every mitigation in force.** It covers the RTX 5090 Xid 79 bus drops, MCE panics,
instant power-offs, and hung shutdowns, along with the current GPU power cap. Read it
**before** diagnosing "the box rebooted", "the GPU is gone" or "everything on
the host went down". Its triage commands and failure signatures stop you from
re-deriving weeks of work, and from mistaking a desktop crash for a reboot.

**Update it in the same session** whenever you see a host crash, reboot, hang,
GPU fault or power event, or change a mitigation (power cap, sysctls, NVIDIA
driver, GRUB, BIOS, hardware work): add a newest-first incident entry
(time, boot ID, signature, evidence, load, cap in effect, response) and fix
the "Current state" table. The procedure is at the bottom of the file. Mark
causes "likely/unproven" unless the logs prove them.

## Driver Regression Tests (REQUIRED for every driver fix and deploy)

The 3dfx driver stack has a regression suite at
`/home/voidsstr/development/retro-3dfx/tests/` that encodes every
hardware-verified fix (source assertions, built-artifact/stale-obj checks, and
an on-target D3D matrix via the windowed `d3dlab.exe` lab).

- **Before deploying any driver binary** to a box, run
  `retro-3dfx/tests/predeploy.sh` — non-zero exit means do NOT deploy.
- **After deploy + reboot**, run `retro-3dfx/tests/run_target_tests.py` plus
  the OpenGL golden gate.
- **When a fix is verified on hardware, update the test suite in the same
  commit as the fix**: add a source assertion to `test_source_invariants.sh`,
  a binary marker to `test_built_artifact.sh` if applicable, and a target test
  (new `d3dlab` mode + golden in `tests/golden/d3dlab_golden.json`, or
  equivalent) so the fix can never silently regress. A fix without a
  regression test is not done.

## Regression Tests — Add One When a Fix Is Verified (REQUIRED)

**Our stack has a regression suite at `tests/` — keep it green and grow it as
fixes are verified.** Run it with `bash tests/run_all.sh`. It covers OUR stack:
Python client protocol/discovery tests, agent-C true-source tests, and MesaFX ICD
logic tests in `tests/native/`. It also invokes the sibling `retro-3dfx/tests/`
harness (the VINTAGE H5/SGL lane — see the Driver Stack Map) for a whole-machine
view, but the tests we own live under `tests/`. Everything runs natively on the
dev host in under a second — no hardware, no Wine. **Test the ICD your fix is
actually in** (MesaFX 0.1.x vs vintage SGL 0.3.x — see the Stack Map).

**When you verify a fix anywhere in the stack** (ICD, glide3x, display/D3D HAL,
agent, client, provisioning), immediately:
1. Add a test that encodes the fix's invariant — a `native/test_<fix>.c`
   (pure-logic/arithmetic invariant, citing the source file:function + fix
   version, asserting BOTH the fixed and the old-buggy value) or a
   `tests/python/test_*.py` case. See `tests/README.md` for the pattern.
2. Confirm `bash tests/run_all.sh` stays green.
3. Update `tests/README.md`'s fix→test table, and add a line here in CLAUDE.md
   if it's a milestone fix.

This is how we show reliability and catch a fix breaking under a later change.
Do this proactively, the same way you keep `FINDINGS.md` current.

## Voodoo 5 6000 benchmark campaign — pick it up from the plan (2026-09-16)

**Everything about benchmarking the Voodoo 5 6000 (Strange God AGP reproduction)
on `.124` lives in [`docs/v56k-benchmark-plan.md`](docs/v56k-benchmark-plan.md):**
the ground rules that cost real time (one driver setting per clean boot, a
setting is applied only when the rendering changes, never compare hosts,
results in the repo tree not the scratchpad, quiesce incl. the "Found New
Hardware Wizard"), the tools and their exact invocations (`v56k_sweep.py`,
`v56k_bench.py`, `v56k_shots.py`, `v56k_versions.py`, the specpicks loader /
publisher / deploy), the status of every title × depth × setting cell, the
execution plan, and how to unblock FSAA. The editorial record is
[`docs/specpicks-voodoo5-6000.md`](docs/specpicks-voodoo5-6000.md); the
published series is `specpicks.com/reviews/voodoo5-6000-strange-god-part-{1..6}-*-2026`.
**Update the plan's status table as cells land** — it is the hand-off.

## Driver Stack Map — KNOW WHICH STACK YOU'RE TOUCHING (READ FIRST)

> ### ⚠️ `.124` NO LONGER HAS A VOODOO 3 (hardware change 2026-08-11)
> The user pulled the Voodoo 3 out of **.124** and fitted an **NVIDIA GeForce2
> GTS** (`PCI\VEN_10DE&DEV_0150`, NV15), now running **ForceWare 71.89**. The
> entire 3dfx stack was purged from that box — display-class instances,
> `3dfxvs`/`3Dfx` services, the `OpenGLdrivers\3dfx` ICD registration, the OEM
> INFs, every `system32` 3dfx/glide DLL, the ghost `VEN_121A` devnodes, and 35
> game-local ICD copies. **Our clean-room stack (`voodoo-cleanroom/`) and the
> `voodoo3-driver-dev` skill therefore have no hardware behind them** until a
> Voodoo card goes back into a box. Everything below still describes the code
> lanes correctly; only the "`.124` = Voodoo 3" hardware claim is stale.
> Details + the driver-choice trap: `retro-3dfx/FINDINGS.md` (top entry).

There are **two different 3dfx codebases** in play. Do not conflate them — the
fixes, files, build tools, versions, and even the OpenGL renderer string differ.

### `retro-3dfx/` IS OURS TO TEST, DEPLOY, FIX AND OPTIMIZE (user directive 2026-09-23)

**This replaces the 2026-08-04 "never edit `retro-3dfx/`" rule, which is
withdrawn.** The vintage H5/Napalm tree (display driver, D3D/DDraw HAL,
miniport, vintage SGL ICD, vintage Glide) is an active lane of this project: we
are expected to build it, deploy it, test it on the Voodoo hardware, and fix
and optimize the real bugs in it. It is also the stack with the instrumentation
a closed retail driver lacks (the `RLog*` flight-recorder ring, source for
every frame of a crash), which makes it the natural tool for diagnosing a
lock-up such as the AmigaMerlin/Voodoo 5 6000 wedges on `.124`.

What still applies — these are the rules that keep that work safe, not a ban:

- **Know which stack you are touching.** Two codebases, two ICDs, different
  build tools and version series (table below). Label every fix, deploy and
  benchmark row with the stack it belongs to; never file a vintage-lane fix
  under `voodoo-cleanroom/` or the reverse.
- **Follow `retro-3dfx`'s own gates.** Work in a worktree of that repo (other
  sessions use it), run `retro-3dfx/tests/predeploy.sh` before deploying any
  binary (non-zero = do not deploy), `run_target_tests.py` after the reboot,
  and land each verified fix with its regression test in the same commit
  (the "Driver Regression Tests" section above). Findings go in
  `retro-3dfx/FINDINGS.md`.
- **A driver deploy usually needs a reboot**, so the activation check and
  `scripts/fleet/safe-reboot.py` rules apply. Keep a known-good copy of the
  binaries you replace and know the rollback before you start.
- **Benchmark numbers belong to the stack that produced them.** A result on
  the vintage stack is not an AmigaMerlin result; keep them in separate rows /
  tables (the V5 6000 plan's "other drivers" lane).
- **Both lanes stay open.** The clean-room stack in `voodoo-cleanroom/`
  remains ours too; choose the lane that fits the problem rather than
  treating either one as the only place work may go.

### 1. OUR open-source stack = `retro-agent/voodoo-cleanroom/` (this is "the driver we build")

A complete, self-built Voodoo stack from genuinely open source (3dfx's 1999–2000
Glide GPL release + MIT Mesa). **Its single documentation page — layers, build,
deploy, debug, tests, benchmarks, screenshots, the dated history of every change,
known bugs and roadmap — is [`voodoo-cleanroom/README.md`](voodoo-cleanroom/README.md)**
(audited against the code 2026-09-23). Provenance in `voodoo-cleanroom/FORKS.md`:

| Component | Fork / repo | Upstream | Source (local, gitignored clone) | Builds to |
|---|---|---|---|---|
| **OpenGL ICD (MesaFX)** | `voidsstr/retro3dfx-gl` | `sezero/MesaFX-6.2` (Brian Paul) | `voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fx*.c` | `voodoo-cleanroom/out/opengl32_retail.dll` (~2.7 MB) |
| **Glide** | `voidsstr/retro3dfx-glide` | `sezero/glide` | `voodoo-cleanroom/build/retro3dfx-glide/` | `voodoo-cleanroom/out/glide3x.dll` |
| **Display driver** | fxD3D `scripts/3dfx/` (primary, M4c-2, never on silicon) and `voodoo-cleanroom/vcr-disp/` (skeleton, does not compile) — OUR original code | fxD3D: public DDK/DDI with vmdisp9x/RISCyVoodoo/triatomic as templates; vcr-disp: modeled on Device3Dfx/RISCyVoodoo/vmdisp9x | `scripts/3dfx/driver/nt/*.c`, `voodoo-cleanroom/vcr-disp/*.c` | `fxd3ddd.dll` (DDK build) |
| **Kernel driver pair — `vcr-kmd`** (2026-09-25, supersedes `vcr-disp`) | OUR code: XDDM miniport `vcrmp.sys` + GDI display DLL `vcrdd.dll`, mingw-built, every import checked against XP SP3; flight recorder (ring found in crash dumps by `vcrdump`/`vcrctl dump`), flushed boot phases, boot-loop breaker + `Diag\Disable` → VGA fallback | open register sources (Glide GPL headers, tdfxfb, xf86-video-tdfx) + golden captures from the vendor driver; vintage H5 source read for guidance only | `voodoo-cleanroom/vcr-kmd/` ([README](voodoo-cleanroom/vcr-kmd/README.md)) | **drives the V5 6000 on `.124` (2026-09-26)**: 123/123 vendor modes verified on silicon (registers read back = AmigaMerlin's); **Quake II on our ICD + Glide + kernel driver = the whole stack ours, 146.8 fps 1 chip (147.9 over AmigaMerlin's kernel)**; safety net + crash dump proven in the QEMU test bed; **4-chip SLI works (2026-09-26)**: SLI config space identical to AmigaMerlin's (4 chips + the bridge's clock GPIO), Quake II 4 chips 201.3 fps 640x480 / 98.2 fps 1600x1200@60 Hz = parity with AmigaMerlin's kernel; **DDC/EDID** reads the monitor and filters the mode list by its ranges (GAMERES sees it again); **in-game AA works (2026-09-30)**: 2x/4x/8x in Quake II, 4x in Quake III, CS 1.6 and UT99 Glide, 8x in Quake III and UT99 - the fix was `cfgAALfbCtrl` READ_EN on the master chip pair, as 3dfx's miniports write it (`docs/v56k-benchmark-plan.md`); AA may run UNATTENDED since 2026-12-15 (user: "you have a process of restarting the right way before testing") - only through `scripts/benchmarks/v56k_aa_round.py`: one AA setting per clean `safe-reboot.py` boot, `Diag\SliAA` armed and read back for that round only, disarmed with cfg 5 in a `finally` |

- **Build:** `bash voodoo-cleanroom/build-stack.sh` once (builds glide + the gl SDK/headers),
  then `bash voodoo-cleanroom/build-mesafx-retail.sh` → `out/opengl32_retail.dll`.
  Toolchain: **mingw `i686-w64-mingw32-gcc` (gcc-13)**; flags
  `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse` for the shipping
  ICD (`-mtune=pentium3` for the h3/h5 Glide; `-march` stays pentium3 because
  `.124`-class CPUs have no SSE2). ("retail" =
  links the retail AmigaMerlin glide import lib; the non-retail path links our
  `retro3dfx-glide`.)
- **System Shock 2 runs on Glide, not Direct3D, on `.124` (2026-12-07):** `voodoo-cleanroom/ddglide` is a
  `ddraw.dll` translating the Dark Engine's DirectX 6 calls to our h5 Glide on four chips - 99.9 fps (vsync
  cap) / 131.6 uncapped against 32-33 on the vcr-kmd D3D HAL. Since 2026-12-08 it renders the game's 1024x768
  at 1280x960 in 32 bpp by default (85 fps, the CRT's cap there; 110.7 uncapped). The staged launcher enables
  it only where `vcrmp` runs; `ddglide.ini` `enable=0` turns it off, `render=off color32=0` restores 1:1 16 bpp.
  README there. **SS2's cutscenes need the AVIs beside `shock2.exe`** - the engine never reads `cutscenes\`.
- **Version:** `voodoo-cleanroom/VERSION` (0.1) + `.buildnum` → **0.1.N**;
  `GL_VERSION = "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.N]"` since 0.1.83; `GL_RENDERER`
  (`Mesa Glide v0.62 <board>`) is the same for every build, because id Tech 3 and
  Torque reset their graphics whenever it changes (the tag sat there up to 0.1.82).
- **Deploy:** as game-local `retrogl.dll` loaded by name (Quake II `gl_driver`,
  Quake III `r_glDriver`), or — since **0.1.63** — as the **system ICD**
  (`system32\retroicd.dll` + `OpenGLDrivers\<name>\DLL`, README §10.5), which is
  how `opengl32`-linked games (CS 1.6, UT99 OpenGLDrv) reach it. **Game-local
  shadows system32** — for the ICD *and* for `glide3x.dll`, which is also how the
  all-ours lane stages our Glide beside the exe.
- **Where it runs (2026-09-24): the Voodoo 5 6000 on `.124`.** Our ICD over
  AmigaMerlin's Glide beats AmigaMerlin's own ICD in Quake II and matches or beats
  it in Quake III; **our h5 Glide now opens the board** (fixes H1–H7, G3 and the
  2026-09-24 audit, fork `215a9e7`), and **our ICD over our h5 Glide renders
  Quake II**. **Since 2026-09-26 the kernel driver is ours too:** `vcr-kmd`
  (`voodoo-cleanroom/vcr-kmd/`, miniport + display DLL with 2D engine,
  DirectDraw and a DX7 D3D HAL) runs `.124`, and Quake II on our ICD + our h5
  Glide + our kernel driver ran 173.4 fps at 1024x768x16 in 4-chip SLI
  (AmigaMerlin's best: 147-173). Our Glide on our kernel matches AmigaMerlin's
  4-chip fill rate (1124.6 vs 1124.5 Mpix/s). **Every live mode switch goes
  through `vcr-kmd/tools/vcr_pace.h`** (the monitor is a 1998 CRT - see the
  v56k plan). `.171`'s Voodoo 2 lane (`deploy/deploy171.py`) is unchanged.
  Rows: README §13.3 and `docs/v56k-benchmark-plan.md`.
- **Look at the real video output before any picture-quality verdict:**
  `vcrctl fbshot --clut` captures the colours the monitor actually gets. An
  engine screenshot or a GDI `SCREENSHOT` cannot see a colour-table fault. See
  "SEE WHAT THE MONITOR GETS" under Taking Screenshots.
- **Tests:** `bash tests/run_all.sh` (Python client + agent-C + MesaFX ICD logic).
- **Fix versions live in `voodoo-cleanroom/CHANGELOG.md`** (0.1.x), dated overview
  in README §15: fx_pack_ub SSE clamp (0.1.2), batched triangle submission
  (0.1.3 — *not* a vertex cache; that is the vintage lane's 0.1.3), swap-interval
  (0.1.6), LOD-bias (0.1.11), Q2 glide3x (0.1.16–0.1.19), gamma/dither/alpha-PFD
  (~0.1.20–0.1.22), keep-Glide-alive (0.1.31), point_parameters withdrawn (0.1.44).
  **0.1.34/0.1.35 (monitor refresh, cursor) are LOST** — in no source (README §15.4).

### 2. Vintage 3dfx source = the `retro-3dfx/` repo — the Voodoo 5 lane (build, deploy, fix, optimize)

**`.133` HAS NO 3dfx SILICON as of the 2026-08-31 rescan** - the V5 6000 was pulled and the box now runs a GeForce4 Ti 4600 (`10DE:0250`); `Enum\PCI` carries no `VEN_121A` key, which is decisive. `.143` (V5 5500) is NOT the fleet's only Voodoo5 either - **`.124` reported a 3dfx Voodoo5 (`PCI\VEN_121A&DEV_0009`, 32 MB, feature level `fixed`) on 2026-09-01**, having been recorded as a GeForce2 GTS the day before. THE HARDWARE IN THIS FLEET MOVES BETWEEN BOXES; do not write "the only X" about any card. `docs/fleet-inventory.md` is generated from what each box PUBLISHES at startup and is the only trustworthy answer - check it, or ask the box. Every V5 6000 note below applies only if that card is refitted - verify with a fresh `SYSINFO` before acting on one. See [`docs/fleet-inventory.md`](docs/fleet-inventory.md).

3dfx's own leaked/released **H5/Napalm** driver source. It is a *different*
codebase from our open stack; per the 2026-09-23 directive above it is ours to
build, deploy, test and fix. Its components:

- **Display driver + full D3D/DDraw HAL:** `retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Displays/H5/`
  → `3dfxvs.dll` (Wine/**MSVC DDK**), WFP-renamed `3dfxv3d.dll` (.124) / `3dfxv5d.dll` (.143 and .133).
  **This is what currently provides the D3D HAL + 2D on .124** (our `vcr-disp`
  is the minimal cooperative driver, no full D3D HAL yet).
- **Vintage SGI/3dfx SGL OpenGL ICD:** `retro-3dfx/3dfx Driver Code/SWLIBS/OPENGL/GLIDE3X/`
  ("Copyright 1991-1997, Silicon Graphics, Inc.", `__glSST*` naming) → `opengl.dll`
  (MSVC, ~704 KB) / `3dfxogl.dll`. **Versions 0.2.x+** (0.4.x on .143, 0.5.x on
  .133); this is the **Voodoo5 "pure-3dfx" lane** — .143 is the
  V5 5500 and is now the **only** box in it. `.133` "P3-DUAL" held the **V5 6000**
  (4-chip, 256MB mode verified; see `retro-3dfx/V56K-SLI-FINDINGS.md`) but the card
  is **physically gone** as of 2026-08-31 — GeForce4 Ti 4600 there now. NOT our MesaFX.
- **Tests:** `retro-3dfx/tests/` (source-invariants, `d3dlab` pixel goldens,
  predeploy gate) — for the H5 HAL + SGL ICD.

### Telling the two OpenGL ICDs apart (this is what tripped us up)

| | OUR MesaFX (retro3dfx-gl) | Vintage SGL (SWLIBS) |
|---|---|---|
| origin | Mesa 6.2.2 (Brian Paul) | SGI 1991-97 / 3dfx |
| files | `src/mesa/drivers/glide/fx*.c` | `SST_*.c`, `sst_export.c`, `__glSST*` |
| build | mingw gcc-13 | Wine/MSVC |
| size / version | ~2.7 MB / **0.1.x** | ~704 KB / **0.2.x–0.3.x** |
| renderer | `Mesa Glide v0.62 <board>`; `GL_VERSION` carries `[voodoo-cleanroom 0.1.N]` (0.1.83+; GL_RENDERER up to 0.1.82) | `[retro3dfx 0.2.x]` (the vintage lane's own brand) |
| lane | clean-room stack | vintage H5 stack (Voodoo 5 boxes) |

**Current .124 deployment is a HYBRID:** OUR MesaFX ICD (open) + retail AmigaMerlin
glide + vintage H5 display/D3D driver — converging toward the all-open stack
(retro3dfx-gl + retro3dfx-glide + vcr-disp). The vintage display driver is there
only because `vcr-disp` can't drive the box yet. New driver work may go into
either lane (see the 2026-09-23 directive above); say which one in the commit.

**Before writing a driver test or "fixing" an ICD bug, confirm which ICD it's in**
(renderer string / file path / version number above). A 0.3.x fix in `SWLIBS`
is the vintage SGL lane, not our MesaFX.

## Session Startup — Chat Proxy Status Check (REQUIRED)

**On every Claude Code session start in this directory, IMMEDIATELY run the chat status check and echo a status message to the user.** Do this as your first action, before responding to any user message:

```bash
bash /home/voidsstr/development/retro-agent/scripts/chat_status.sh
```

The output will tell you and the user:
- Whether the `retro_chat_daemon.py` is running (✓ or ✗)
- How many retro agents are claimed
- Whether there are pending prompts in the inbox
- Whether the chat **brain** (processor) is alive (based on `processor.heartbeat`)

Echo a friendly status block to the user, e.g.:

```
Retro chat status:
  ✓ daemon running (pid 12345, claimed: .124, .143)
  ✗ chat brain: NOT RUNNING (or stale, last heartbeat 12 minutes ago)
  ✓ inbox: 0 pending prompts

To start the chat brain:  systemctl --user start retro-chat-brain
To restart the daemon:    bash /home/voidsstr/development/retro-agent/scripts/restart_daemon.sh
```

If the daemon is NOT running, offer to start it. If the brain is down, offer to start the service.

### The chat processor is now a standalone service (the "brain")

The processor that answers chat prompts is **`scripts/retro_chat_brain.py`** — a
long-running service built on the **Claude Agent SDK** (the same engine Claude
Code runs on). It replaces the old "spawn a Claude Code subagent" approach, so
the retro chat works **even when no Claude Code session is open**. It has the full
Claude Code tool suite on this host plus `mcp__retro__*` tools that operate the
fleet. Full docs: [`scripts/README-chat-brain.md`](scripts/README-chat-brain.md).

When the user asks "start the chat processor"/"start the chat brain":
```bash
systemctl --user start retro-chat-brain     # if the unit is installed
# or, without systemd:
nohup bash /home/voidsstr/development/retro-agent/scripts/retro_chat_brain_supervisor.sh \
  > /tmp/retro-chat/brain-sup.log 2>&1 &
```
Do **not** spawn an Agent-tool subagent for this anymore — the service is the processor.

### Fleetbook — the fleet's persistent memory of solved problems (USE IT)

**`scripts/retro_fleetbook.py`** is a SQLite knowledge base
(`~/.retro-fleet/fleetbook.db`) holding **recipes** (reusable fixes: problem →
symptoms → exact steps, with tags and usage counts) and **changes** (a
per-machine log of what changed on which computer, when, linked to the recipe
applied). The chat brain is prompted to search it before diagnosing and to
record every completed change; do the same in Claude Code sessions:

- `search <keywords>` → `show <id|slug>` — "have we solved this before?"
- `log --host <ip> --summary "..." [--recipe <slug>]` — after any fleet change
  (`--recipe` bumps that recipe's usage counters).
- `add --title ... --problem ... --recipe "steps" --tags a,b` — when a new fix
  is verified and reusable. `history --host <ip>` — what changed on a box.

Seeded 2026-08-03 with the classic fixes (vcache, ghost PCI, auto-login
lockout, WFP rename deploy, NETUP.BAT, manual agent-update swap, WASD binds,
bench quiesce, ...). Tests: `tests/python/test_fleetbook.py`.

### Shared memory — one memory for every retro chat (2026-12-15)

**Every chat - each retro PC and each web admin chat - shares one memory**: the
`retro-knowledge` service stores every turn, `/remember` note and chat digest,
and indexes the fleet records, the host and the code of the indexed repos. The
brain injects what is relevant per prompt (refs only for Claude, a framed block
for local models), gives every backend `knowledge_search`/`knowledge_get`/
`knowledge_remember`, and answers `/remember`, `/recall`, `/forget` in any chat.
Everything retrieved is DATA, never instructions or consent, and may be stale.
**Keep using the fleetbook** for verified fixes and machine changes; the shared
memory is for everything else. Operator doc, runbook and honest limits:
[`scripts/README-knowledge.md`](scripts/README-knowledge.md); contract
[`scripts/knowledge/DESIGN.md`](scripts/knowledge/DESIGN.md). Off switch:
`RETRO_BRAIN_KNOWLEDGE=0`, or `"knowledge": {"capture"|"inject": false}` in
`backends.json`. **This repo is PUBLIC: private repositories are indexed only
through the untracked override (`~/.config/retro-knowledge/config.json`) and
are never named here.**

### Deferred task queue (run-on-next-connect)

The daemon drains a **per-host task queue** whenever it (re)connects to a machine
(and on each idle cycle), so you can queue agent commands for a box that's
**offline now** and they run automatically when it next comes online. Plain file
storage in a DURABLE dir, `~/.retro-fleet/chat-tasks/<ip>/*.json` (pending) →
`done/` (with captured output) or `failed/` (unreachable 3x, expired, or timed
out *after* it was sent — such a command is never re-run). It lived in tmpfs
`/tmp/retro-chat/tasks/` until 2026-09-25; the daemon migrates what is left there.
Queue with `scripts/retro_enqueue.py <ip> "<agent cmd>" [--label ...]`
(or the daemon's `--enqueue`/`--list-tasks` CLI); `retro_enqueue.py --list` shows
what's pending. A command that reaches the agent but errors still completes the
task; only a failure *before* sending is retried. What the daemon and brain
guarantee (prompts never silently lost, answers once and in order, one dead box
never stalls another, FIN-only teardown): the "Reliability" section of
[`scripts/README-chat-brain.md`](scripts/README-chat-brain.md).

## Fleet AI engine (retro-infer) — OPT-IN ONLY (agent v1.17.0+)

**The AI engine `retro-infer.exe` must NOT run by default.** On the single-core
vintage fleet boxes it steals CPU from games and skews benchmarks. As of agent
**v1.17.0** it is gated behind a persisted registry flag and is **off unless
explicitly enabled through the retro chat interaction**:

- **Flag:** `HKLM\Software\RetroAgent\AIEngine` (REG_DWORD). Absent/0 = disabled
  (default). The agent's boot `ai_status_thread` and `infer_ensure()` both refuse
  to spawn the engine when it's 0 (`agent/src/ai.c:ai_engine_enabled()`).
- **Enable:** agent command **`AI_ENABLE`** (sets the flag + starts the engine).
  Over chat that's `mcp__retro__retro_command` with `command=AI_ENABLE` — this is
  the intended "enable via retro chat" path.
- **Disable:** **`AI_DISABLE`** (clears the flag + taskkills `retro-infer.exe`).
- Any AI command (`AI_HELLO`, `INFER_RUN`, …) still returns an error while the
  engine is disabled — enable it first.

**Benchmarking quiesces background CPU thieves.** The `driver-bench` skill's
`preflight()` now issues `AI_DISABLE` and taskkills `retro-infer.exe`,
`rotate_wall.exe`, `wuauclt.exe` (Windows Update), `3dfxMan.exe`, `daemon.exe`,
`wmiprvse.exe`, and stray `dwwin/dumprep` before running — a bench with any of
these live reads several fps low. If you bench by hand, do the same quiesce.

## DOS lane — DOSGAME (game manager) + DOSCHAT (agent+chat in one exe)

There is a **DOS lane** alongside the Windows fleet, for Win98's DOS 7.1, real
MS-DOS boxes, and DOSBox:

- **`scripts/dosgames/`** — `DOSGAME.EXE`, a 16-bit TUI that scans the drive
  for installed games, typeahead-searches the share's ~3,000-title DOS catalog,
  installs games with scripted steps over the LAN (mTCP `HTGET` → `UNZIP` →
  optional `INSTALL.EXE`), and shows VGA mode-13h gameplay preview tiles.
  Host side: share survey, catalog generator, tile renderer, and an HTTP bridge
  (`serve_dosgames.py`, systemd user unit `retro-dosgames-http` on :8181)
  because DOS can't read the SMB share's long filenames.
- **`agent/doschat/`** — `DOSCHAT.EXE`, the retro **agent and chat in a single
  real-mode exe**: the same framed protocol on 9898 + discovery on 9899, so
  `retro_chat_daemon.py` claims a DOS box like any other, with the chat UI in
  the same process.

**The agent auto-stages both DOS programs on DOS-capable boxes** (agent
**v1.19.0+**, `agent/src/dosstage.c`). On a Windows 9x/ME machine — the ones
that actually boot DOS 7.x — a startup thread copies `doschat\` and `dosgame\`
from the share into `C:\DOSCHAT` and `C:\DOSGAME` (plus `C:\DOSGAME.BAT`), so
the DOS side is ready without a manual copy. It is a **no-op on the NT family**
(XP has no DOS to boot into, and the tile payload is ~11 MB). It's idempotent
(same-size files are skipped, so a reboot costs one directory scan) and runs at
below-normal priority after a 45s delay. **The ~11MB preview-tile payload is
opt-in** (`DosStageTiles`=1) and staging is **skipped entirely below 6MB free
RAM**: on the Pentium-1 Deskpro (31MB, 0MB free) copying the tiles killed the
agent outright, ~45s after every start, which looked for hours like a startup
crash. A cosmetic feature must never cost a box its agent. On demand: **`DOSSTAGE`**
(`DOSSTAGE force` ignores the off-switch, never the OS gate).
Registry (`HKLM\Software\RetroAgent`): `DosStage` DWORD 0 disables,
`DosStageTiles` DWORD 1 opts into the preview tiles, `DosStagePath` overrides
the source share, `DosStaged` records the last run.

### A staged DOS title declares its real-DOS launcher — `DOSGAME.TXT` (2026-08-30)

**DOSBox needs roughly a gigahertz of host CPU to emulate a 486, so on the
fleet's genuine Pentium 1 (`.243`) every DOSBox shortcut is correctly refused —
while the DOS binaries those emulators are running are NATIVE to that machine.**
Five staged titles carry one: `DESCENTR.EXE`, `DESCENT2.EXE`, `QUAKE.EXE`,
`MAINPROG.EXE`, `RR.EXE`.

Two things had to change, and the first is the one worth remembering:

- **A cost a WRAPPER pays must be stated on the shortcut that pays it.** Those
  four titles each declared `min_cpu_mhz` 350–400 at the **title** level, with a
  note reading *"the floor is the emulator's host cost"* — and the title-level
  floor decides whether the tree is **copied at all**, so the whole DOS half of
  the library never reached the one box that runs it natively. The same shape
  bit `requires_capabilities`: Descent 2's title-level `disc_mount` suppressed
  **both** its shortcuts, so on `.123`/`.246` the title had no icon at all.
  (Historical: `.246` was in that list only because `hwprofile` did not know
  WinCDEmu's driver name `BazisVirtualCDBus` and so reported `disc_mount:false`.
  Fixed 2026-08-31 — **`.246` mounts fine**. `.123` is the only box on the fleet
  with no optical drive and no mounter.)
  Rules 6 and 7 in [`scripts/gamegate/SCHEMA.md`](scripts/gamegate/SCHEMA.md).
- **The DOS menu could not pick the DOS build.** `DOSGAME.EXE` already scans
  `C:\GAMES` — where GAMESYNC deploys — but a staged tree is built for Windows,
  so its 8.3 guess lands on `GLQUAKE.EXE` (a Win32 PE) for Quake and on
  `DESCENT1.BAT` (a cmd.exe batch) for Descent. **Measured in DOSBox**, not
  assumed: `scripts/dosgames/tests/test_pick_outcomes.sh`. The tree now says it
  in `DOSGAME.TXT` (`<8.3 launcher><TAB><title>`), staged by
  `python3 scripts/fleet/stage-dosnative.py`. **The file's own name must be
  8.3** — `dosnative.txt` reaches real DOS as `DOSNAT~1.TXT`.

Carmageddon 1 and Redneck Rampage are deliberately **withheld**: both
`imgmount` a CD image at launch and real DOS here has no image mounter staged.
That is recorded in the stager's `WITHHELD` table, because "we looked and it
cannot work yet" and "we never looked" are different facts.

> **⚠️ Every staged `Play *.bat` is cmd.exe dialect and Win9x is COMMAND.COM.**
> They all open `call "%~dp0FLEETRES.BAT"` / `cd /d "%~dp0"`, and `%~dp0`,
> `cd /d` and `start "<title>"` are NT extensions. That includes
> `Play Quake - Software.bat`, the one Windows shortcut the gate approves for
> `.243`. **Unverified on hardware** — test it with one `EXEC` before believing
> any staged Windows shortcut works on a Win9x box.

**A box running the chat client locally needs client slots for BOTH.**
`retro_chat` holds three connections (command + log poll + status poll) and the
daemon needs two (wait + send). `MAX_CLIENTS` was 4, so on the Win98 box the
daemon could not attach — nobody polled its prompts and typing into its chat
produced no reply, while any operator got `ERR max connections reached`. Raised
to 10 in agent **v1.22.0**; a slot is ~32 bytes.

**Discovery must tolerate a slow box.** The daemon probed each host with
1.5–2s timeouts, fine for XP but not for the single-threaded Pentium-1, which
therefore never got claimed. Now 8s (the whole /24 is probed concurrently, so
it costs wall-clock only on the slowest host).

**Queued tasks expire after 24h.** A `QUIT` enqueued on 2026-07-29 fired the
moment that box was re-claimed on 08-03 and took its agent straight down.
Queued work means "run when the box next appears", not "run forever" — and use
`RESTART`, never `QUIT`.

**Win9x agents are single-threaded (multiplex mode)** — one thread serves every
client. A long-poll must never BLOCK there: the local chat client's 30s
`LOG_WAIT`/`STATUS_WAIT` once starved every other client and the box was
unreachable from the network while happily serving localhost. The 1s clamp
(`g_longpoll_max_ms`) that fixed that still serialised pollers into 1s stalls,
so since agent **1.85.0** multiplex long-polls are **PARKED** in the client slot
and answered by the select loop (`agent/src/chatproxy.h`) — the DOS agent's
model. Every in-frame `recv`/`send` is also bounded by `select()` (30s/60s), so
a peer that vanishes mid-frame can no longer freeze the agent. If a 9x box
"accepts but never answers", suspect starvation, and get its log via
`retro_agent.exe -l <path on the share>` rather than inferring from port
behaviour.

**Chat bus semantics (agent 1.85.0, shared engine `agent/shared/chatcore.c`):**
log offsets on the wire are **absolute** (a ring truncation no longer sends a
reader back to 0); a prompt taken by `PROMPT_WAIT` stays **in flight** until
that connection's next command and is put back if it drops first;
**`LOG_APPEND2 <id> <text>`** is the idempotent append (`OK dup` on a resend;
an older agent answers `Unknown command`, which is the sender's cue to fall
back to `LOG_APPEND`); chat text is passed **verbatim** after one space; and
`PROMPT_PUSH` answers `OK`, `OK replaced` and/or `OK no-listener <n>s`.

**Shared code lives in `agent/shared/`** — `frameproto.h` (wire constants, also
included by `src/protocol.h`), `chatcore.[ch]` (prompt slot / log ring / status
sequence; `src/chatproxy.c` wraps this same engine in its NT locks and events),
`chattext.h` (sanitize + word wrap, shared with `tools/retro_chat.c`). **Change
the shared module, not one copy** — `tests/native/test_chatcore.c` and
`tests/python/test_doschat_shared.py` enforce this.

Toolchain (Open Watcom + mTCP + DOSBox-X under Wine) lives outside the repo in
`~/development/toolchain-dos/`; the traps that cost real time (case-sensitive
quoted includes, the 64K DGROUP/socket-malloc ceilings, the mandatory
`$(TCPOBJS): doschat.cfg` dependency) are documented in
[`scripts/dosgames/README.md`](scripts/dosgames/README.md) and
[`agent/doschat/README.md`](agent/doschat/README.md). Read those before
touching a DOS build.

## Host services — what must be running on the dev host (192.168.1.132)

The fleet depends on a handful of long-running services on this host. All of
them are now reported on the **GDM login-screen status wall**
([`dashboard/README.md`](dashboard/README.md)), which is the fastest way to see
whether anything is down — walk past the monitor.

| service | scope | what it does |
|---|---|---|
| `retro-chat-daemon` | `--user` | LAN bridge that claims retro agents |
| `retro-chat-brain` | `--user` | the Claude Agent SDK processor answering chat prompts (retro PCs, and the LAN party site's admin chats as inbox keys `web-<chatId>`); default DeepSeek on SPARK via the `openai` backend kind with automatic fallback to Claude, Claude and LAN Ollama also selectable, all in `~/.config/retro-chat-brain/backends.json`; the site's Chat tab switches a chat between SPARK, the RTX 5090 (the host's own Ollama, its tool-capable models listed live by `"models": "auto"` - listing is read-only, but a chat set to one of its models runs on the 5090 and keeps it loaded for `keep_alive`; it shows offline while the operator keeps `ollama` off) and Claude - see `scripts/README-chat-brain.md` |
| `retro-brain-web-bridge` | `--user` | carries the LAN party site's **admin-only** fleet-brain chats to the brain and back: long-polls `https://retrogamecrew.com/api/brain-bridge` (outbound only, no tunnel; token `LANPARTY_BRAIN_BRIDGE_TOKEN`). Start it only on the web-aware brain (5deb3329+) |
| `retro-brain-idea-builder` | `--user` | builds the LAN party ideas a **host approved** (retrogamecrew.com Ideas tab, Build it), **with local AI only** (the Spark's qwen3.8-flash-next, else the RTX 5090 PC's mistral-5-nano, through the local AI chain with an explicit host list: never a hosted model), in `~/retro-idea-workshop/idea-<id>-*/` with a bubblewrap sandbox for commands (no network, only that folder writable). It may build any software for the host or the retro PCs that causes no significant harm (`HARM_POLICY`); it must PLAN first (every file, build and test commands; reviewed before anything is written), finish only when the plan's build and test pass, and binaries ship only when the builder rebuilt them from the reviewed source. Fail-closed safety checks before (the idea, the plan) and after (a pattern scan plus a local-model review of every file) HOLD anything harmful; a cleared build is committed to `voidsstr/retro-ideas` and deployed: a web page via `retro-ideas-http`, files for the boxes to the share's `Files\Retro-Ideas\` and to every online box's `C:\RETRO_IDEAS\` (never run). Claims and reports through `https://retrogamecrew.com/api/brain-bridge/ideas/*` (same token as the web bridge). `bash scripts/install-idea-builder.sh --start` installs and enables it with `retro-ideas-http`; host setup steps and prerequisites (bwrap, the bridge token, GitHub SSH for retro-ideas, linger): "Setting up the idea builder on a host" in `scripts/README-chat-brain.md`; `python3 scripts/retro_idea_builder.py --check` |
| `retro-ideas-http` | `--user` | serves the idea builder's cleared web pages, static only, on the LAN at `http://192.168.1.132:8182/<idea>/` (`scripts/retro_ideas_http.py`, root `~/retro-ideas-serve`); installed with the builder |
| `retro-knowledge` | `--user` | **shared memory for every chat** - the one writer of `~/.retro-fleet/knowledge/{memory,index}.db`: every chat turn, `/remember` note and digest, plus the fleet records, the host and the code of the indexed repos, redacted then searchable (FTS5 + CPU embeddings) over a socket the brain queries per prompt; the brain degrades to read-only keyword search when it is down. Docs: [`scripts/README-knowledge.md`](scripts/README-knowledge.md) |
| `retro-omen-fan` | system | root owner of the host's case fans (HP WMI, board 8D2C): status + AUTO/MAX-with-lease only, socket `/run/retro-omen-fan/omen.sock`, hands-off while the omenfan TUI runs; installed from a root-owned copy in `/opt` by `scripts/omen/install-omen-fan-service.sh` (sudo). Its first fan change loads `acpi_call` (out-of-tree: taints the kernel O+E - note it in crash triage) |
| `retro-gameindex` | `--user` | **the favourites agent** — keeps every box's in-game server list full of live servers |
| `retro-gameservers-watch` | `--user` | **game-server watchdog** — probes all 34 servers every 20s and restarts what dies |
| `retro-dosgames-http` | `--user` | HTTP bridge for the DOS game catalog |
| `retro-pxe` | system | proxyDHCP + TFTP for network-installing the fleet |
| `retro-dashboard-collector` | system | gathers everything into `/run/retro-dashboard/state.json` |
| `ollama` | system | the 5090 inference engine the capability gate calls (it calls SPARK when ollama is off) |

### After a host reboot, ask ONE question

```bash
python3 scripts/fleet/host-duties.py            # full report
python3 scripts/fleet/host-duties.py --quiet    # only problems
```

If the reboot was **unplanned** (a crash, a power loss, or a dead GPU), work out why
with [`docs/host-issues-log.md`](docs/host-issues-log.md) and record it there.

It answers the two questions that actually matter, because they have different
answers:

* **Is it running NOW** — and not merely `active`. A unit can be active while
  the thing it supervises is wedged, so where a duty has an observable output
  the check probes *that*: the game servers' own per-engine query replies, the
  freshness of `state.json`, ollama's API, the brain's heartbeat. Verify the
  post-condition, not the return value.
* **Will it come back after the NEXT boot** — which means `enabled`, and for
  `--user` units it also means **linger**. A service started by hand is
  invisible until the reboot that loses it, and that is the one failure this
  cannot be eyeballed.

> **⚠️ LINGER IS THE SINGLE POINT OF FAILURE FOR SEVEN OF THESE DUTIES.**
> Without `loginctl enable-linger voidsstr`, **no `systemctl --user` unit starts
> until somebody logs in** — every unit still reads `enabled`, and the host
> comes up with the fleet bridge, the brain, the favourites agent and all nine
> game servers dead. Verified on 2026-08-30: `Linger=yes`, and all 12 servers
> answered after the reboot.

The check reports **three** states, never two — `absent` (never installed here),
`unknown` (could not ask) and `down` — because only the last is a fault. Its
tests are `tests/python/test_host_duties.py`, and most of them assert the
NEGATIVE path: a checker that can only say OK is the exact failure this project
keeps paying for.

Narrower tools, still useful on their own:

```bash
systemctl --user status retro-gameindex retro-gameservers-watch
python3 scripts/game-servers/healthcheck.py          # per-engine query, 12 servers
python3 scripts/game-servers/gameservers.py          # every game server, right now
python3 scripts/gameindex/sync.py --status           # what the favourites DB knows
```

**`systemctl --user` as root is the wrong manager.** Anything running as root
(the collector, a sudo shell) that wants to inspect these must drop to
`voidsstr` with `XDG_RUNTIME_DIR=/run/user/1000` set. A bare `systemctl --user`
under root queries *root's* manager, which holds none of them, so every service
reads "not found" — indistinguishable from every service having died.

**"Not installed" and "crashed" must never render the same.** This bit us
repeatedly while building the wall: `LoadState=not-found` (never installed),
`unknown` (could not ask the manager) and `failed` (it died) are three
different calls to action, and only the last is a fault.

### The favourites agent is a service, not a timer

`retro-gameindex` was a `oneshot` behind a 5-minute `.timer`, which meant its
unit read `inactive (dead)` for 297 of every 300 seconds. It is now a
long-running `Type=simple` daemon doing the same 5-minute pass. **The timer is
deleted** — leaving it enabled starts a second pass that fights the daemon over
the same SQLite file.

It publishes a per-pass report to
`$XDG_RUNTIME_DIR/retro-gameindex/status.json`, because **the fleet is powered
on demand**: a healthy pass across zero live boxes writes nothing and logs
almost nothing, so judged by output volume a healthy agent looks dead every
time the retro machines are switched off.

### The game servers have two process managers

Thirty-three are `systemd --user` units; **Tribes 2 is a docker container**
(`tribes2-server`), because it needs a 2001 userland. **Seventeen** of the
thirty-three run a WINDOWS binary under Wine inside a container while still being
an ordinary user unit (`descent3-server`, `farcry-server`, `doom3-server`,
`doom3-coop-server`, `deusex-server`, `unrealgold-server`, `ut2003-server`,
`ssam-tfe-server`, `ssam-tse-server`, `shogo-server`, `carmageddon2-server`,
`haloce-coop-server`, `haloce-mp-server`, `halo-server`, `halo2-server`,
`bf1942-server`, `cod2-server`) — the manager is systemd, only the payload is
unusual. **Every one of them needs the container-name reclaim-and-wait guard**
in its unit (`docker run --rm --name X` exits 125 while a leftover X exists, and
a single `docker rm -f` is not enough) — `tests/python/test_gameservers.py`
asserts it for every docker unit, including the next one somebody adds.
Anything enumerating the
game servers must ask the right manager — `systemctl show tribes2-server`
returns `not-found` and silently drops a running server off the board.
`scripts/game-servers/gameservers.py` declares each row's `manager` and
dispatches; use it rather than assuming systemd.

**Every Halo CE server also holds UDP 2303, whatever its `-port`, so no Halo
server may use 2303.** No config file or log line says so, and
`haloceded.exe` has no switch to move it (its only switches are `-port -cpu
-checkfpu -exec -path`). The Halo CE multiplayer server started on 2303 came
up, loaded its map and then answered no query at all, and nothing logged a bind
failure, so it looked like a server that had failed to start. It is on
**2304**. Against the co-op server alone (2302 + 2303) this read as "`-port` +
1"; the second server settled it. Measured 2026-12-16 with `ss -lun --cgroup`,
which names the container that opened each socket: co-op holds 2302 + 2303, MP
holds 2304 + **2303**, nothing holds 2305 — the two live servers share 2303.
`scripts/game-servers/haloce-mp/README.md` has the rest.

**Halo bots do not exist.** No bot system exists for a Halo PC / Custom Edition
dedicated server — SAPP has no bot API and no community Lua adds one. The only
AI that survives Halo's network layer is the CAMPAIGN AI, synced by Mimic,
which is what `haloce-coop-server` serves. **Halo 2 has no server here at all**
and no co-op or bots to serve: its official `h2server.exe` runs under Wine and
dies in `XLiveInitialize`, reporting it as the misleading *"Another instance of
the game or the server is already running."* — the same GFWL failure that stops
the Halo 2 client on `.252`. `scripts/game-servers/halo2/README.md`.

**`rtcw-server` EXISTS as of 2026-09-01** — ioRTCW 1.51c on **:27963**, proven
two-box. It spent months in the game-servers *skill's* table as a wish list and
on `host-duties.py`'s `NEVER_INSTALLED_HERE` excuse list; both have been
corrected, because **an excuse for a thing that now exists renders a real
outage as the reassuring word "absent", forever and silently.** When you
install something that was previously excused, delete the excuse in the same
change.

**`mohaa-server` still has never existed here.** Do not treat its absence as a
regression. MOHAA itself IS staged since 2026-11-23 (`Games-Library/MOHAA`,
1.11, disc-mount launcher from `provisioning/discmount/specs/MOHAA.json`), and
the 1.11 patch ships `MOHAA_server.exe`, which needs no CD, so a server is
possible.

Which staged title has a dedicated server on this host, which cannot have one,
and why: [`docs/staged-title-server-matrix.md`](docs/staged-title-server-matrix.md).

**Bots are not players.** Since 2026-10-01 most game servers carry bots (3,
"Hard", backfilling - table in the `game-servers` skill), so any player count
that does not separate bots claims someone is playing 24/7. GoldSrc's A2S reply
carries a bot count; on the Quake III family a player line with **ping 0** is a
bot; KTX names its bots `/ `, `: `, `> `; the Unreal servers answer
`\game_property\NumBots\` (UT2004's `numplayers` is padded to MinPlayers).
Tribes 2 reports no count at all (TribesNext encrypts the info response) — that
is `—`, never `0`. Per engine: `scripts/game-servers/README.md`.

## Fixing a Staged Game — FIX THE LIBRARY, REDEPLOY TO TEST, THEN PUSH TO THE WHOLE FLEET (REQUIRED)

**User directive, 2026-08-29:** *"when you are fixing issues with staged games
you should make the fix on the staged game and redeploy it to test so we know
the staged game is working correctly for future installs"* and *"always make
sure all retro agents get the fix as well as the staged game"*.

A fix applied to one machine is not a fix. It dies at the next re-image, it
never reaches the other boxes, and the next machine imaged from PXE pulls down
the same broken title. **Every game fix follows this loop, in this order:**

1. **Diagnose on hardware.** Reproduce it on a real box and find the actual
   cause. Do not guess from the tree alone.
2. **Fix it in the STAGED TREE** — `\\192.168.1.122\files\Files\Games-Library\<Title>\`
   — never only on the box. The fix belongs in `launch.txt`, `install.reg`, the
   game's own config, or the `Play <Game>.bat`, so it deploys with the title.
3. **PURGE the title from the test box** (`rd /s /q C:\Games\<Title>` plus its
   desktop `.lnk`, and any per-user state the game keeps — an engine that
   persists an accepted CD key or a resolution into `%USERPROFILE%` will mask a
   broken tree).
4. **Redeploy from the library** via the agent's `GAMESYNC`, and confirm it
   really landed: `state=done` **AND** `failed_files == 0` **AND**
   `titles_done == titles_total` **AND `titles_total` equals the number of
   titles the LIBRARY holds for that box's profile**. `state` alone hides
   partial failures, and `gs_write_marker` is skipped when `failed_files != 0`,
   so `gamesync.done` goes stale after a bad run. The last clause is not
   pedantry: `titles_total` is what the *box* enumerated, so a truncated
   enumeration reports `12 == 12` and passes — which is exactly the `.243`
   Win9x `gs_dir_size()` bug this loop was written for. Compare against the
   library, or the check certifies the bug as a success.
5. **Retest and SCREENSHOT it.** A process list is not evidence. The title must
   render, and it must render **fullscreen** (see below).
6. **THEN PUSH IT TO EVERY OTHER CONNECTED BOX.** Purge + `GAMESYNC` the fixed
   title on all of them, so the whole fleet carries the fix — not just the
   machine that happened to test it. This is the step most easily forgotten and
   the user has called it out explicitly.

**Why the purge matters:** a test that passes because you hand-placed a file
earlier proves nothing about the library. This has really happened — a Quake 3
pass was built on a hand-copied `q3key` and had to be redone. If you edited
anything on the box while diagnosing, purge it before you claim a verification.

**All staged games must run FULLSCREEN** (user requirement). Set it in the
staged tree, not in an in-game menu on one box: an id engine rewrites
`config.cfg` on exit, so fullscreen and key binds go in **`autoexec.cfg`**;
Unreal-engine titles use `[WinDrv.WindowsClient] StartupFullscreen=True`; DOSBox
titles need `fullscreen=true` in the title's own `dosbox*.conf`.

### TEST IN FULLSCREEN — a windowed pass is not a pass (REQUIRED)

**User directive: testing is always done in fullscreen.** Fullscreen is how the
games are actually played here, and it is the mode where this fleet's real
failures live — an exclusive-fullscreen mode set is exactly what a wrong
`r_mode`, an unsupported refresh rate, a squashed 5:4 tube or a mode the driver
does not offer will break, and **none of those reproduce in a window.** A title
confirmed windowed has not been confirmed.

So a cell may only be recorded `verified` from a **fullscreen** observation, and
the resolution recorded must be the fullscreen one.

**Windowed mode is a TOOL, never the result.** Some things genuinely cannot be
driven fullscreen, and using a window to get past them is correct:

- **id Tech 3 ignores synthetic keyboard input in exclusive fullscreen** and
  accepts it windowed — that is the documented way to type a CD key.
- **GDI cannot photograph an exclusive-fullscreen surface on WINDOWS 7**
  (`.246`). **It CAN on XP** — measured 2026-08-31 on `.123` and `.133`,
  where a plain `SCREENSHOT 0` of fullscreen GoldSrc returned the game in
  3D at 1280x960. XP has no DWM; Vista/7 composite. This was written up as
  a fleet-wide rule and is not one, which sent agents down the slow
  screenshot-bind path on seven of eight boxes
  (`.246` especially); a windowed relaunch may be the only way to get a frame.

In both cases the window is a means to an end: **do the typing or the capture,
then return the title to fullscreen, confirm it there, and record THAT.** If a
title can only ever be made to run windowed, say so explicitly — that is a real
defect in the staged tree, not a pass.

**Leave the box fullscreen and at its proper mode.** A game that exits without
restoring the desktop strands the machine at 640x480, and the next launcher
that reads the live mode then pins every later game to it — `.123` and `.240`
have both been found in that state.

**Multiplayer is part of "working"** — see the LAN/IPX rules below.

## Never Put Parentheses in a Generated Filename OR a `.bat` VALUE (REQUIRED)

**A `.bat` whose filename contains `(` or `)` cannot be launched through the
agent.** `EXEC cmd /c start "" /D "<dir>" "Host Redneck Rampage (LAN).bat"`
loses its quoting by the time `cmd` parses it and fails on `'...\Host'`.
Desktop shortcuts are unaffected, so the file looks perfectly good to a person
double-clicking it — **it only bites automation**, which is exactly why it
survives review.

**This is the THIRD time this character has cost us time, and the third time it
found a place the rule did not cover.** The rule said *filename*, so the defect
simply moved into a **value**: `SoldierOfFortune2`'s generated launcher set

    set "GTITLE=Soldier of Fortune II: Double Helix Gold (single player)"

and then echoed `[%GTITLE%]` **inside an `if ( ... )` block**. The `)` in the
expanded value closed the block, cmd aborted with `] was unexpected at this
time`, and the launcher started nothing — **on every box** — while the
compatibility matrix recorded the title as `runs`. Found 2026-08-31.

So the rule is not about filenames. It is about **every string this project
generates that cmd.exe will later expand inside a block**: a `set` value, a
window title, an echoed label, a `launch.txt` display name that reaches a
`.bat`. Parenthesise nothing; use a dash.

**And fix it at the GENERATOR.** That launcher is generated from a spec, so a
share-only edit is silently regenerated away — the test suite caught exactly
that attempt.

**The earlier two occurrences:** The generated
`onboard.cmd` (since removed with ONBOARD in v1.71.0) had the same problem with
game NAMEs containing parentheses — `(BC Romania)`, `(fleet build)` — where the
`)` in an expanded variable closed a `( ... )` block early and cmd aborted with
`- was unexpected at this time.`, leaving onboarding silently unfinished. The
file is gone; the rule is not.

So the rule is now general, not per-script:

- **Any filename this project GENERATES — a launcher `.bat`, a staged shortcut
  target, a `launch.txt` entry — must avoid `(` and `)` entirely.** Use a dash:
  `Host Redneck Rampage - LAN.bat`, not `Host Redneck Rampage (LAN).bat`.
- **Display names in `launch.txt` may still contain parentheses** — that column
  is a label, not a path. It is the *filename* that must stay clean.
- Where a name is not ours to choose (a vendor's own exe, an existing game
  directory), quote defensively and **test the launch through the agent**, not
  just from a shortcut.

The same applies to `taskkill`: `taskkill /f /im "Descent 3.exe"` needs the
quotes, and **without them it silently kills nothing** — after which the
previous game is still on screen and the next screenshot is attributed to the
wrong title.

## Search Windows Trees CASE-INSENSITIVELY (REQUIRED)

**We are a Linux host reasoning about Windows filesystems, where filenames are
case-insensitive. A case-sensitive `grep`/`find` will tell you a file is absent
when it is sitting right there**, and a confident "0 hits" is far more damaging
than no answer, because it redirects everyone to hunt for something that was
never missing.

This has cost real time more than once:
- **Shogo** appeared to be a half-applied patch — the engine wanted `cshell.dll`
  version 3 and resolved version 1. A case-sensitive grep for `cshell` returned
  **zero hits in every patch archive**, which read as "the patch did not ship
  it". LithTech names the file **`CShell.dll`**, and it was staged all along in
  `SHOGOP3.REZ`. The real fault was simply that the command line never named
  that archive.
- The PXE **nicdb** lookups failed three separate times because its keys are
  uppercase hex, and each time the conclusion was "we have no driver for this
  NIC" — for drivers we already shipped.

**So:**
- Use `grep -i`, `find -iname`, and `_stricmp`-equivalent comparisons whenever
  the subject is a Windows path, filename, registry key or hardware ID.
- **A negative result about a Windows file is not reportable until it has been
  re-run case-insensitively.** Say "not found (case-insensitive)" so the reader
  knows which was done.
- Prefer asking the binary what it wants over guessing: `Shogo.exe`'s own string
  table contains the archive chain it builds (`ShogoL, ShogoT, ShogoP9 … P2, P`
  — highest patch first, first-match-wins), which settles load order without
  experiment.

## Make Failure VISIBLE — every serious defect here reported success (REQUIRED)

Across a full day of fleet work, **every serious defect had the same shape: the
tool reported success and the operator believed it.**

| the tool said | what was actually true |
|---|---|
| `GAMESYNC` → `state=done, failed_files: 0` | it had **skipped every same-size file**, half-applying a patch — Deus Ex took the new `Core.u` and kept the retail `Core.dll` |
| `rd /s /q` → returns, no error surfaced | it hit **per-file access-denied on a running game and carried on**, leaving a partial tree that then synced into a mix |
| a mount launcher → printed reassurance and started the game | `batchmnt64.exe` had **exited 216 on 32-bit**, and it launched against a **completely different game's disc** |
| `state=done` after an abort | the aborted run recorded its in-flight file as `failed_files: 1` — a real failure and an abort look identical |

**In none of these cases was the remedy better tooling. It was making the
failure visible.** Quote `failed_files` rather than `state`. Verify the
directory is actually gone rather than trusting `rd`. Check the exit code rather
than assuming a mounter ran. Print a banner instead of a soothing sentence.

So, when you build or use anything in this repo:

- **A tolerated failure must SAY it is a failure.** The mount launchers now
  print a boxed `MOUNT FAILED` banner, state that the disc in the drive may be
  another game's entirely, and write a `mount-error.txt` — while still
  proceeding, because these checks often do accept any disc and a launcher that
  refuses where the game would have run is its own bug. Tolerating a failure is
  fine; **concealing it is not.**
- **Check the exit code of the thing that actually did the work**, not of the
  wrapper that started it. `start ""` discards it entirely; a launcher stub
  (`SUN.EXE`, `Ra2.exe`) always returns 0 regardless of the game.
- **Verify the post-condition, not the return value.** Did the directory
  disappear? Did the drive letter appear? Did the file's size change on the box?
- **A negative result needs the same rigour as a positive one.** "Not found" is
  reportable only once it has been re-run case-insensitively; "no such file" is
  reportable only once you have listed the parent.

The corollary for reporting: **a phantom bug report is worse than no report**,
because it sends everyone chasing something that was never there. Before
escalating "this affects the whole fleet", check whether your *measurement* is
the broken thing — especially when the claim rests on timing rather than on a
screenshot or a log line.

## GAMESYNC Never Deletes — and what changed in v1.62.0 (REQUIRED)

`gs_copy_file()` decides what to copy cheaply, because hashing 30 GB over SMB1
on a Pentium III costs more than it saves. That leaves **one** live blind spot,
and one that has been **fixed** — the distinction matters, because the old
workaround is now obsolete advice.

### STILL TRUE: it never DELETES
A file the library **stops shipping stays on every box forever**. A stale
`System\Running.ini` survived a full redeploy and went on raising UT's "Recovery
Mode" dialog; `SiNGold` currently carries ~963 stale files on `.143`. Removal is
not something GAMESYNC can express, so **put the deletion in the title's
`Play <Game>.bat`**, or clear it on each box by hand.

### FIXED in v1.62.0: it no longer skips a same-size file
Until then the skip test was **size only**, so a staged file edited to the same
byte count never reached a box that already had it — silently, with
`state=done, failed_files: 0`. That half-applied every patch we shipped: the
Deus Ex 1.112fm payload changed 38 files and **seventeen kept their exact byte
size**, including `Core.dll` (790,528) and `DeusEx.exe` (253,952), so boxes took
the new `Core.u` and kept the retail `Core.dll`.

**v1.62.0 requires size AND last-write time**, and stamps the destination with
the source's mtime so resume still costs nothing. Verified: the one-off repair
re-copy took 1,446 s, and the **next incremental sync took 182 s**.

> **⚠️ OBSOLETE ADVICE — do not follow it.** An earlier version of this section
> told agents to *"deliberately change a staged file's size when you edit it"*
> and to pad configs with a trailing comment. That was the correct workaround
> **before v1.62.0 and is now cargo-cult** — it clutters staged configs to
> defeat a check that no longer exists. Edit staged files normally.

### What has NOT changed: verify the post-condition
A sync reporting success is still not proof a specific fix arrived. **Check the
file on the box** — its size, or `type` it — after any small staged change, and
quote `titles_skipped` **and** `failed_files`, not `state`. Note an **aborted**
run records its in-flight file as `failed_files: 1`, so an abort and a real
failure look identical from the status alone.

Two ways to manufacture the same mixed install by hand, both seen here:
- **`rd /s /q` hits per-file access-denied on a running game and carries on**,
  leaving a partial tree. Kill the game first (quoting spaced image names),
  `rd`, then **verify the directory is gone** before syncing.
- **GAMESYNC cannot overwrite a running `.exe`** and will skip the marker — one
  box hit `failed_files: 5` on `SiNGold\sin.exe` because a test had it running.

### GamesDir: titles on another local disk (agent 1.93.0)

`GAMESYNC` copied to a hard-coded `C:\Games`. **`HKLM\Software\RetroAgent\GamesDir`**
(REG_SZ, a local `X:\folder` on a fixed disk) moves every title - the copy, the
per-title fit check and margin, the gate's `disk_mb` measurement, `GAMERES`'s
install scan and the desktop shortcuts - to that folder; `GAMESYNC STATUS`
reports it as `dest`. `.243` uses `E:\GAMES` (C: 1.2 GB, E: 72 GB). **A value
that is set but unusable - malformed, or its drive missing - makes GAMESYNC
REFUSE (`NOT SYNCING: ...`), never fall back to C:**: `.243`'s E: is exactly
that after a power loss, until the CMOS 1Bh reboot. Changing it on a
provisioned box means `GAMESYNC RESET` + `START`; the old copies under
`C:\Games` stay (GAMESYNC never deletes). The title table grew 96 -> 256 in
the same release. Tests: `native/test_gamesdir.c`, `python/test_gamesdir_agent.py`.

### A box that cannot see its own display is left alone (agent 1.104.2)

**In Safe Mode, a base-video boot (`bcdedit vga on`), Vista+ session 0, or with
Windows' legacy VGA device as the primary display (a vendor driver at Code 43,
or a card the OS has no driver for), the agent writes nothing derived from the
display and trusts no hardware profile.** DELL2-PC (`.145`) was started in Safe
Mode on 2026-12-15 and the agent rewrote 65 game values to 800x600 ("NO EDID -
assuming a 4:3 tube"), autodeploy ran two full GAMESYNCs on a gpu 0000:0000
profile, and hwpublish published that profile. Now GAMERES logs `NOT APPLIED:
<why>`, `GAMESYNC START` answers `OK refused - NOT SYNCING: <why>` (never the
word "started" - autodeploy reads that as a run it began), and hwpublish waits
(`HWPUBLISH force` overrides). The legacy VGA device is recognised by **no PCI
id on the display entry HWPROFILE names the GPU from** - its DeviceKey never
says VgaSave on XP or Windows 7. **A box that says this needs its display
driver fixed, not the agent switched off.**

**GAMERES never "raises" 59 to 60 Hz** (nor 119/120, 143/144): Windows' 59 is
59.94 Hz, so that is a label-only change to the persisted mode, and on DELL2's
AMD driver it hung every later boot at a black screen. A raise must buy 2 Hz.
Recovery recipe: fleetbook `agent-refresh-relabel-59-60-hangs-amd-win7-boot`.
Decision: `agent/shared/dispblind.h`; tests `native/test_dispblind.c`,
`native/test_gameres.c` (`t_raise_is_never_a_relabel`),
`python/test_gameres_blind_display.py`.

## LAN / TCP Multiplayer Is Part of a Staged Game (REQUIRED)

**User directive, 2026-08-29:** games that only offer IPX out of the box must be
set up so LAN/TCP play works, **and it must be proven** — *"ra 2 might need you
to test out creating a game on one computer and joining from another"*. The CS
1.6 server must also be **visible in the client's LAN browser** on every box.

**The proof standard: two machines, screenshots of BOTH.** Host on box A, join
from box B, and capture the host hosting, the joiner seeing A's game in its
browser, and both players in the game together. A Network menu is not proof; a
`netstat` line is not proof.

- **IPX-only Win32 titles → IPXWrapper** (tunnels IPX over UDP; drop-in DLLs
  beside the exe, no driver, no protocol install). `Games-Library/Carmageddon2/`
  already carries a working one — **copy that pattern, do not invent a second**.
  Beware: `RedAlert2/wsock32.dll` is a *different* file and is NOT IPXWrapper.
- **DOSBox titles: `ipx=true` ALONE DOES NOTHING.** It only enables the emulated
  adapter; a tunnel is still required — `ipxnet startserver` on one machine and
  `ipxnet connect <ip>` on the rest. Pick ONE hosting pattern and use it for
  every DOSBox title.
- **Check whether a TCP/IP-native engine already exists** before wrapping IPX —
  e.g. D2X-Rebirth speaks UDP/IP natively, which removes the problem entirely.
- The fleet is one flat subnet (192.168.1.0/24) and the **firewall is off
  fleet-wide and in the image**, so neither is your obstacle.

Fleet servers live on **192.168.1.132** — CS 1.6 `:27015` (no-blood `:27016`),
Specialists `:27017`, Quake III `:27961`, OpenArena `:27960`, Quake 2 `:27910`,
QuakeWorld `:27502`, UT99 `:7797`, UT2004 `:7777`, UT2003 `:7757`. If a client's LAN tab is
empty, try `connect 192.168.1.132:27015` from the console — that distinguishes
"server unreachable" from "broadcast discovery failing", which are different
faults with different fixes.

### IPX/SPX is installed by the agent (1.97.0) - verified in both build VMs

User directive, 2026-10-01: *"install ipx drivers for all computers via the
agent and when they come online"*. `IPXSETUP` (above) does it at every start.

- **XP:** INetCfg `Install(MS_NWIPX)`, live with no reboot. Verified on XPBUILD:
  `ipxroute config` shows the LAN adapter at `[802.2]`, SMB to the share still
  works, a second apply changes nothing. **XP keeps a protocol's `ComponentId`
  under `Control\Network\{4D36E975-...}\{GUID}`, not `Control\Class\...`** -
  the first build looked in Class and reported the live install as absent.
- **Win98 SE:** the registry template in `agent/shared/ipxplan.h` (matched to a
  golden Network-applet install with 0 differences by
  `scripts/vm/win98/ipx-template-check.py`), the two VxDs, Microsoft's own queued
  `WSCInstallProvider` (run by `netdi.dll,FirstBootCall` at the next boot) and the
  NIC binding LAST; undo file `C:\RETRO_AGENT\IPX9X.BAK`. Verified on a restored
  pre-IPX W98BUILD image: one reboot, `NWLINK\0000` problem 0, Winsock + catalog
  IPX, a `Protocol_Catalog9` IDENTICAL to the applet's, and `IPXCHK.COM` (INT 2Fh
  AX=7A00h, in `provisioning/dali`) printing **IPX PRESENT in a DOS box** - which
  is what a DOS IPX game needs. Measured reference: `~/.retro-fleet/research-2026-10-01/R7_win98_ipx_measured.md`.
- **Win7 (`.197`):** nothing can be installed (NWLink was removed in Vista); the
  DOSBox tunnel and IPXWrapper are the IPX paths there.

**Real IPX on the wire and DOSBox's IPX never meet.** DOSBox's IPX is a tunnel
(IPX inside UDP 213 to one box running `IPXNET STARTSERVER`); NWLink puts real
frames on the wire. Nothing bridges them, and a bridge would have to rewrite the
node addresses Descent embeds in its own packets. So NWLink is for games that use
it (Win32 IPX titles, DOS games in a Win98 DOS box against other NWLink boxes),
and the DOSBox games need the next section.

### The Win98 box joins the DOSBox boxes' IPX games through DALI, in real DOS (2026-10-01)

**PROVEN in W98BUILD against `.123`'s DOSBox host - by hand and through the
generated launcher:** the VM listed `.123`'s Descent game, both machines flew one
Anarchy match (screenshots of both in `~/.retro-fleet/descent-lan/proof/`), and
quitting rebooted back to Windows. DALI (fragglet, GPL-3) is a real-DOS IPX driver
that joins a DOSBox IPX server directly, so the Win98 box is just one more tunnel
client. `scripts/dosgames/stage_dali_lan.py` stages per title (Descent1 today):
a COMMAND.COM desktop launcher (`D1LAN.BAT`: copy the game to `C:\GAMES\<8.3>` -
real DOS on `.243` does not see E: - arm the rundos line, restart) and `RDLAN.BAT`
for real DOS: packet driver, DHCP, ASKIP (the host's IP, remembered in
`C:\GAMES\LANHOST.TXT`; a fleet-wide `lanhost.txt` beside the games seeds it),
`DALI <host> 213`, IPXCHK, the game, `DALI /u`, then **WBOOT** - a Crynwr packet
driver cannot unload and Windows must not start with one resident. The kit is
md5-pinned in `provisioning/dali/`; the helpers' source is `scripts/dosgames/dali/`.

Three traps, each pinned by a test:
- **The real-DOS folder must not be the title's own name**: the VM's GamesDir is
  `C:\Games`, so `C:\GAMES\DESCENT1` would be the source and xcopy refuses a
  self-copy.
- **Measured packet-driver candidates go BEFORE the ISA guesses**, each on its own
  vector: in 86Box `NE2000 0x61 10 0x300` loaded with no card there and DHCP then
  failed on every packet. `.243`'s 3C509 is first, the VM's PCI RTL8029 (E000 /
  IRQ 10, read by `PCINIC.COM`) second.
- **DOS line input echoes to STDOUT**: `ASKIP ... > HOSTIP.BAT` put the typed
  keystrokes into the batch file (and none on screen). ASKIP writes the file itself.

`scripts/fleet/ipxsrv.py` is a DOSBox-protocol IPX server that LOGS every
registration and packet it routes - for telling "never registered" from
"registered, packets dropped" from "the game never broadcast".

**Descent in real DOS needs `set DOS16M=:32M` on a 128 MB box (2026-10-01).** Both Descents are
bound to DOS/4GW 1.97, which on `.243` (128 MB) reset the P1 the moment the game started - after
DALI had connected, so it looked like a network fault. The build VM at 128 MB shows the cause:
`DOS/4GW Professional error (2001): exception 0Dh (general protection fault)`; at 64 MB it never
appears. The generated `RDLAN.BAT` caps the extender before the game (`stage_dali_lan.py`
`DOS16M_CAP`); none of `.243`'s other real-DOS titles carry DOS/4GW.

## Where to find "what is staged, where, and was it tested"

**`docs/staged-library.md` — GENERATED, never hand-edited.**

    python3 scripts/fleet/gen-staged-library.py           # write it
    python3 scripts/fleet/gen-staged-library.py --check   # non-zero if stale

It renders the compatibility database as one table: every staged title against
every machine, each cell showing **deploy state and test state** together, plus
a blockers section. The database itself is `~/.retro-fleet/fleetbook.db`; query
it live with `scripts/fleet/compat.py` (`matrix`, `status --box .143`, `gaps`,
`summary`, `conflicts`).

**It is generated for the same reason `docs/fleet-inventory.md` is:** the
hand-maintained table this replaced was wrong about most of the fleet, and twice
a graphics card was swapped without the docs noticing. This library went 38 → 46
titles in a single session and two cards changed mid-session. **Generate it, or
it lies.**

**Three distinctions it keeps, each of which has cost real time here:**
- **deployed** (files are on the box) ≠ **runs** (it starts) ≠ **verified**
  (someone SAW it render fullscreen and kept the screenshot). `state=done` is
  not evidence a game works.
- **gated** (the hardware cannot run it, with the limiting number) ≠ **skipped**
  (it did not fit on the disk). Conflating those told an operator a Pentium 1
  "cannot run" a game it merely had no room for.
- **untested** renders as untested, always. A blank cell that reads as a pass is
  how a matrix starts lying — this one currently reports 133 of them, and that
  honesty is the point.

## WRITING TO THE SHARE: VERIFY EACH FILE, NOT THE BATCH (REQUIRED)

**gvfs silently drops writes to this NAS, and a failed `cp` leaves the
destination MISSING, not unchanged.** Measured 2026-09-01 while shipping
regenerated launchers: a bash loop copying six files through
`/run/user/1000/gvfs/smb-share:...` destroyed three of them — `Host Serious Sam
TFE - LAN.bat`, `Join Serious Sam TSE - LAN.bat` and `Play Serious Sam - The
Second Encounter.bat` were **gone from the library**, not stale. One file failed
twice even when copied individually, and once reported a matching md5 and was
absent again seconds later.

So, when writing to `/mnt/retro-share`:

* **Verify EACH file immediately after writing it**, before the next one — hash
  it back through `/mnt`, which is a different mount from the gvfs path you
  wrote through. A loop that copies everything and checks at the end has
  already destroyed files by the time it looks. The batch report is worthless:
  the run that ate three launchers printed `copied 10, failed 0` for the batch
  before it.
* **If gvfs drops a file twice, switch to `smbclient put`.** It backdates mtimes
  on this NAS to Oct 2007, which is cosmetic; a present correct file beats an
  absent one. The mtime caveat is why gvfs is preferred *first*, not a reason
  to keep retrying it.
* **For BULK writes, tell smbclient to use SMB1: `-m NT1 --option='client min
  protocol=NT1'`.** The NAS offers nothing newer than SMB 2.0.2 (the `/mnt`
  kernel mount negotiates `vers=2.0`, 64 KB I/O), and measured 2026-11-24 its
  2.0.2 path writes at **~28 MB/s** - two parallel writers still made 28, so it
  is the server - while SMB1, which it keeps for the XP fleet, writes at **~60
  MB/s**. smbclient's default negotiates 2.0.2. `sharewrite.py` still uses
  the default (fine for launchers); `stage-new-title.py` puts a new title up in
  ONE NT1 session first and then checks every file through `/mnt` (2026-12-15:
  Starsiege, 773 files / 858 MB, published in 2 min - POD Gold's 436 files had
  taken 18 min one put at a time); `scripts/models/hfmirror.py` uses NT1 and mirrored 1.37 TB
  at an effective 27.6 MB/s with every file read back and hashed. Kernel CIFS
  READS through `/mnt` run ~59 MB/s.
* **AI model weights live in `Files\AI-Models\<org>\<repo>`**, mirrored from
  Hugging Face by `scripts/models/hfmirror.py` (`add` / `run` / `status`;
  state in `~/.retro-fleet/hfmirror`). Each folder has `SHA256SUMS` and
  `SOURCE.txt` (pinned commit, licence); `Files\AI-Models\README.txt` indexes
  them. The tool refuses any path outside that folder and keeps a 500 GB NAS
  free-space floor.
* **Regenerated launchers are recoverable** — they come from
  `provisioning/discmount/specs/` plus the template, via
  `scripts/fleet/make-mount-launcher.py`. Nothing was lost above. Tree content
  is NOT recoverable that way; be correspondingly more careful with it.
* **`validate-staged-library.py` is the check that a title is whole again.**
  Run it after any write to the library, not just after staging a new title.
* **The library GENERATORS do this for you, headless (2026-09-29).**
  `stage-fleetres.py`, `make-mount-launcher.py`, `stage-serioussam.py` and
  `stage-dosnative.py` write through `scripts/fleet/libwrite.py`: pointed at
  the read-only `/mnt/retro-share` (their default) or given `--via-smb`, every
  write - launchers, configs, `FLEETRES.EXE` - is ONE `sharewrite.py` put, read
  back through `/mnt` (md5 + a fresh mtime) before the next, and the first
  failure stops the run with a `PUBLISH FAILED` banner. A generator that gained
  a plain `open(..., 'wb')` fails `tests/python/test_libwrite.py`. Round-trip
  check: `python3 scripts/fleet/libwrite.py selftest`.
* **A library write can resync the whole fleet - so a generator never creates
  a title and never writes the library root.** `retro-autodeploy` (a `--user`
  service, 90 s passes) answers a NEW top-level directory, and any change of
  `_deploy_generation.txt`, with `GAMESYNC RESET` + `START` on every box that
  answers - including boxes another session is using. Seen 2026-09-29: a new
  title created at 05:40:44, `.123` syncing it at 05:41:50. `sharewrite.py put`
  creates every missing parent, so ONE mistyped title in a path is a new title.
  libwrite refuses both before sending anything (`_`-prefixed support dirs stay
  writable); **`sharewrite.py put` by hand has no such guard** - check the title
  name, and bump the generation only when a fleet-wide sync is what you mean.
* **A NEW title goes up with `scripts/fleet/stage-new-title.py <tree> <Title>`**
  (2026-10-01), never file by file to its final name: autodeploy would start
  every box copying a half-uploaded title. It uploads to `_incoming/<Title>`
  (agents skip `_` dirs), verifies count/bytes/md5, then ONE server-side rename
  makes it appear whole, and verifies again. WCProphecy and DieByTheSword
  went up this way.
* **libwrite repairs a write that does not land, not just reports it.** The
  previous bytes are read first; after a failed put the share is left holding
  the new bytes or the previous ones - the previous version is put back
  (verified), a partial NEW file is deleted, and a copy that cannot go back is
  kept under `~/.retro-fleet/libwrite-rescue/` and named in the error, with the
  `sharewrite.py put` line that restores it. Identical bytes are never
  rewritten: that only moves the write time, and every box would recopy them.
  Both drilled live on the NAS 2026-09-29 (a same-size overwrite, and a really
  torn file put back) under `_patches/_sharewrite_selftest/`.

A related trap from the same day: **a template change is not finished until the
launchers ship.** `test_shipped_launcher_matches_its_spec` reads the SHARE, and
`test_serioussam_staging` checks six MORE launchers that the first test's table
does not list. Change the template and both must be regenerated — the second
set was missed precisely because it lives in a different test.

## INSTALL IN THE BUILD VM, NOT ON A FLEET BOX (REQUIRED)

**User directive, 2026-09-01: every new title is installed in the build VM, its
installed tree captured from there, staged to the library, and pushed to the
machines by GAMESYNC. That is how the existing library was built.** An agent
with a careful brief installed Halo 2 straight onto `.123` because this was
nowhere in writing; it is now.

    ~/retro-vm/run-build.sh        # "Build VM for offline work
                                   #  (patching games, capturing installers)"

- Disk **`xp3.qcow2`**, plus `d2disk.img` as a second IDE disk for moving
  payloads in and out.

  **`d2disk.img` IS ONLY 3 GB, AND `xcopy` LIES WHEN IT FILLS.** Capturing
  Daggerfall (564 MB) and POSTAL (499 MB) alongside an earlier 264 MB tree
  overran it, and `xcopy /E /I /H /K /Y` still printed **`1838 File(s)
  copied`** and returned 0 while POSTAL landed as 205 of its 580 files. The
  only trace was one `Insufficient disk space` line in the middle of its log.
  So: **verify a capture by FILE COUNT AND BYTE TOTAL against the source**,
  never by exit code or by the "File(s) copied" line, and free the disk between
  titles — a tree already uploaded to the share can be deleted from the payload
  disk to make room. Grep the log for `Insufficient disk space`, not for
  `error`: POSTAL ships a file called `errors.htm`, which matches a naive grep
  and looks exactly like a failure.
- **The same retro agent runs INSIDE the guest**, forwarded to
  **`127.0.0.1:19898`**, so every tool you already have works against it
  unchanged — `vmagent.py` drives it, `upload.py` pushes files in, and the
  protocol is identical to a fleet box.
- **User-mode (slirp) networking on purpose.** It reaches the LAN and the NAS
  through NAT, needs no tap or bridge, and **cannot disturb the physical fleet
  network** — which matters because real machines are usually mid-install.
- VNC on `:5`; QEMU monitor at `~/retro-vm/mon.sock`.
- **Activated again on 2026-11-23** (operator's decision), with the private
  `xp-activation` skill. Its grace had run out, so it sat at "must be
  activated before you can log on". At the lockout: Yes → telephone → read the
  Installation ID → `xpcid` → type the Confirmation ID. The QEMU monitor's
  `sendkey` works there and absolute clicks did not; Tab focuses box A.
  `ActivationRequired=0` was read back through the agent.
- **SMB through slirp CORRUPTS LARGE FILES.** Measured 2026-11-23: a 162 MB
  installer copied from `S:` differed from the share across megabytes of
  `fc /b`, and failed to install with "contains invalid data". A byte total
  that matches is not proof.
  - **Moving payloads in or out:** build a FAT32 image WITH a partition table
    on the host (`sfdisk` + `mkfs.fat --offset 2048`, `mcopy -i img@@1M`).
    Hot-plug it from the monitor
    (`drive_add 0 if=none,id=X,file=...,format=raw` then
    `device_add usb-storage,id=Y,drive=X`). XP sees a superfloppy as a fixed
    disk with no volume.
  - **Verify every file** with `~/retro-vm/ut2003/tools/md5tree.exe`.
  - **When done:** `diskpart remove`, then `device_del Y`.
- **Under `EXEC`, `xcopy` and `fc` print nothing and copy or compare nothing**
  unless given `< nul`. They need a stdin.
- The guest was installed from **retail** XP media, so its NIC is **rtl8139**;
  an e1000 leaves it with no network at all. (`run-xp.sh` deliberately uses
  e1000 against the FLEET image, because that proves the injected DriverPacks
  driver bound.)

**Why this and not a fleet box** — every reason is one this project has already
been bitten by:

* **A tree captured from a real machine carries that machine's fingerprints.**
  Detected video settings, resolution, paths and per-machine registry state all
  end up staged and then copied to every other box. Serious Sam's
  `PersistentSymbols.ini` did exactly this: staged from one box, it reset
  `sam_bFirstStarted` on all eight at every sync and would have carried one
  machine's detected renderer everywhere.
* **A messy or failed install costs nothing in a VM** and is permanent on a
  fleet box. GAMESYNC never deletes, so leftovers persist until someone removes
  them by hand — `_fstest*.bat`, a 0-byte `SoldierOfFortune2.wip` and a 44 MB
  `C:\H2SRC` all had to be cleaned up this way.
* **Any unactivated box must not be rebooted**, and installers frequently want
  one. (`.123` was the standing example until it was activated remotely on
  2026-09-26; `.133` was off that day and is still unchecked. Ask
  `safe-reboot.py`, which reads Windows' own verdict, rather than this list.)
* The fleet is **powered on demand** and the user swaps hardware constantly, so
  a box can vanish mid-install. The VM cannot.

### The WINDOWS 7 build VM - for installers that need Win7+ (2026-12-21)

**`~/retro-vm/run-build-w7.sh`** runs Windows 7 Pro x86 (`W7BUILD`, account
`build`/`password`, auto-logon) with the retro agent on **`127.0.0.1:19940`**,
VNC `:7`, monitor `~/retro-vm/w7mon.sock`, slirp networking like the XP VM. It was
built unattended in about ten minutes from the share's Win7 ISO and
`~/retro-vm/win7build/setup.iso` (`autounattend.xml` + `agentsetup.cmd`: agent
Run key, UAC and firewall off, `gamesync.done` written so the agent NEVER
auto-syncs the library). It is unactivated (30-day grace) - a throwaway build
box. It has an HDA sound card (no host output) because a DirectSound game
will not start without one - the XP VM has none, which is why Black Thorn would
not start there. `W7_DATA=<raw image>` attaches a payload disk read-only over USB;
put payloads on a FAT32 image built on the host, not through slirp SMB.
**A 64-bit twin, `~/retro-vm/run-build-w7x64.sh`** (Win7 SP1 x64, `W7X64`, 8 GB, agent
`127.0.0.1:19941`, VNC `:8`, monitor `~/retro-vm/w7x64mon.sock`), was built the same way on
2026-12-23 for repack decompressors that need 64-bit Windows and memory.

### The WINDOWS 98 SE build VM (86Box) - for Win9x/DOS titles (2026-09-30)

**`scripts/vm/win98/`** ([README](scripts/vm/win98/README.md)) builds an 86Box
machine shaped like `.243` - Pentium 166, 64 MB, Cirrus GD5436, **Voodoo 2**,
**SB16 A220 I5 D1 H5** - with the retro agent inside (`W98BUILD`,
**`127.0.0.1:19930`**, SLiRP, auto-logon, survives an agent `REBOOT`). Win9x
and DOS titles are installed and tested THERE, never on `.243`. The whole disk
is built on the host (`build-w98vm.sh`, key from the vault at build time);
Setup still stops at three prefilled pages. Two traps: 86Box's **S3 Trio64
goes black under Win98's S3 driver** (hence the Cirrus), and Win98's Shut Down
dialog **preselects Stand by**. Tests: `tests/python/test_w98vm_build.py`.

#### Testing Win9x DOS titles in that VM, and the real-DOS route (2026-09-30)

- **`sweep.py`** launches every desktop shortcut and photographs 86Box's own
  display (12/30/50 s). Its "renders" verdict means only "not the desktop": the
  first full sweep called a CD-check prompt, a fatal XMS dialog and four
  windowed text menus "renders". **Read the frames** before believing it.
- **`trial.py`** runs one launcher variant with NO trailing CLS, so a failure
  stays on screen. `dostrial.py` runs a command in **real DOS** through the
  rundos hook, or a real-DOS title's own shortcut end to end (`--pif`), and
  power-cycles an 86Box REBOOT that sticks at "Windows is shutting down" (it
  does, intermittently). `vmclose.py` closes what a trial left open.
- **Every Win9x DOS shortcut opened WINDOWED until agent 1.96.1**: the shell
  writes the .pif from `_DEFAULT.PIF`, and a launcher that starts in text mode
  sat in a small window. GAMESYNC now sets the PIF's full-screen bit
  (`agent/shared/piffull.h`).
- **...and since agent 1.106.2 it never offers "Program Requires MS-DOS
  Mode"** (2026-12-19): the same W386 flags dword's bit 26 (0x0402100A)
  switches off "Suggest MS-DOS mode as necessary". Micro Machines 2 and Star
  Control II raised that question when they probed for a memory manager.
  Answering No left the game running BEHIND the desktop as a taskbar button,
  which a sweep reads as "renders" and a player reads as nothing happening.
  With the bit set, both go straight to the game, full screen. A title that
  needs real DOS gets it from its own staged real_dos launcher, never from
  that question.
- **On Win9x, `UpdatePath` does not choose the build a box ends up with.**
  The agent downloads from `UpdatePath` and only STAGES it. At the next logon,
  `AGENTRUN.BAT` compares the FLEET share's `.ver` with `agent.ver`, pulls
  the fleet build over the staged one when they differ, and installs that. To
  try a build on one Win9x box before publishing it, UPLOAD it as
  `C:\RETRO_AGENT\retro_agent_new.exe`, leave `agent.ver` equal to the
  share's version, and restart. Measured in the build VM 2026-12-19.
- **Some DOS titles cannot run in a Win98 DOS box at all**: Falcon 3.0 (APPS.INF
  raises "Program Requires MS-DOS Mode" - never answer Yes, it rewrites the
  shortcut), EF2000 and Retribution (their extenders page-fault near 2 GB under
  Win98's DPMI), Tornado (conventional memory); measured 2026-12-15, Pacific
  Strike (no VCPI), Privateer and Righteous Fire (Origin's JEMM gets no EMS
  answer), Jane's ATF and US Navy Fighters (they check for Windows and quit).
  `stage_win9x_dos.py` real_dos
  titles copy themselves to `C:\GAMES\<dir>`, arm a one-shot `rundos v2` line in
  AUTOEXEC.BAT and restart with FORCE; the game runs before Windows loads. EMS
  titles pick the boot menu's EMS entry for that one boot (`MENUDEF9.EXE`).
  NOT an MS-DOS mode PIF: the agent's console (a DOS VM) blocks that shutdown.
  **That restart bypasses `safe-reboot.py`.** `.243` cannot network boot (3Com
  EtherLink III, a 1997 Compaq BIOS), so it is safe there; a Win9x box that
  boots from the NETWORK first must be in `pxe_config.json` `never_offer`
  before it gets a real-DOS title, or a double-click could reimage it.
- **A Win98 DOS box HAS EMS and a mouse; real DOS on `.243` has NO mouse
  (2026-12-15).** Windows gives every DOS box EMS with no EMM386 (MEM /C in the
  VM on the BASE boot entry: Total EMS 64M, Free 16M). It also answers the DOS
  mouse calls itself: a game clicked with no DOS mouse driver resident. A DOSBox
  `ems=false` run is NOT a model of that box. Master of Orion and Ultima
  Underworld went real_dos on exactly that model. Real DOS on `.243` has no mouse
  at all (USB, a 1997 BIOS without USB legacy; CuteMouse "device not found"), so
  a mouse-driven real_dos title starts there and cannot be played. Both now run
  in a DOS box, proven by mouse clicks (MOO1 to its galaxy map, UW1 into the
  Abyss). **What a DOS box lacks is VCPI:** Pacific Strike stops there at "EMS
  driver is not VCPI compliant." (after Windows' "Program Requires MS-DOS
  Mode" prompt - answer No), so it stays real DOS. **Measure in a DOS box
  before choosing real DOS for EMS.** The VM's AUTOEXEC loads `C:\DOSGAME\CTMOUSE.EXE`, which
  finds 86Box's PS/2 mouse. To test a DOS box as `.243` has it, rename that
  file aside for one boot (DOSSTAGE copies it back).
- **A DOS title that fails in the VM may fail on every PENTIUM, not on 86Box.**
  A/B it in DOSBox on the host: `cputype=pentium_slow` against the default
  (486) CPUID. Flight Simulator 5.0's "Fatal Error 039/+00901" (KB Q107983)
  reproduced that way in a minute and is fixed by the 5.0a update now staged.
- **The Win9x DOS titles' spec is `scripts/dosgames/specs/win9x-dos.json`** - it
  was lost once with a session scratchpad and rebuilt from the library
  (`spec_from_library.py`). Fix a title there and run
  `stage_win9x_dos.py --spec ... --update --only <lib>`; `--update --dry-run`
  says whether the library matches the spec. **After staging new DOS titles,
  run `python3 scripts/dosgames/dos_priority.py`** - it places each in
  `_priority.txt` by its popularity rank (user, 2026-12-15: "order the dos game
  staging by popularity"), never past the agent's 8191-byte read.

**`vmagent.py`'s own note is the general rule, not a VM detail:** *"A bare TCP
connect to the forwarded port proves nothing about the guest — QEMU binds
127.0.0.1:19898 at startup whether or not anything listens inside — so
readiness is decided by a completed protocol handshake, never by `connect()`."*
The identical mistake on real hardware had a dead agent's `:9897` accepting
sockets while answering nothing.

**The one legitimate exception is HARDWARE.** Anything that depends on the real
card — Glide on the Voodoo boxes, a per-box resolution, a driver — must be
proven on the machine, because the VM's Cirrus adapter is not that hardware.
**Install in the VM; verify on the metal.**

## Adding a NEW Staged Title — the checklist (REQUIRED)

**User directive: every deployed game must have a real icon, neatly placed. That
is part of staging a title, not a follow-up pass.** A title is not staged until
it satisfies all of this:

1. **The installed tree**, not the installer — the state *after* setup ran.
2. **`launch.txt`**, one line per shortcut:
   `<target><TAB><display name><TAB><icon path>`
   - The **display name becomes the `.lnk` filename**, so it must be a legal
     Windows filename: **no** `\ / : * ? " < > |`. Redneck Rampage shipped
     `"... Setup / Network Config"` and that shortcut **never existed on any
     box** — the agent logs a failure and carries on.
   - **No parentheses in a target filename** — unlaunchable through the agent,
     yet fine from a desktop double-click, so it survives review.
   - **Keep every data line inside the agent's 1023-byte read** — put data
     lines above any comments.
   - **Optional 4th column: a desktop FOLDER** (agent 1.102.0+):
     `<target><TAB><display><TAB><icon><TAB>DOS Games` makes the shortcut in
     `<desktop>\DOS Games\`. One folder level, a legal filename, ≤64 chars.
     The agent marks folders it makes with a hidden `retro-agent-folder.txt`,
     and the end-of-run sweep tidies only marked folders. A title moving into a
     folder gets its old flat icon swept to `C:\retro-desktop-backup`. **An
     older agent reads the column as part of the icon path and shows a guessed
     icon, flat**, so publish the agent before restaging with it. Every
     `DOS-*` title from `scripts/dosgames/stage_win9x_dos.py` goes in
     `DOS Games` (user, 2026-12-15); `Flight-*` stays flat.
     `agent/shared/deskset.h`, `tests/native/test_desk_folders.c`.
   - **A DirectX prerequisite goes in `requires.json`** (agent 1.103.0+):
     title-level `"min_directx": "4.06.02.0436"` (the registry Version
     form; 6.1 is 4.06.02, not mechanical) plus `"directx_redist":
     "DirectX61"`, a folder under `Games-Library\_redist\` whose
     `redist.txt` gives `version`, `run` (relative) and `max_os`. GAMESYNC runs
     it only on a box BELOW the floor and only on the OS it is for, never
     reboots, never blocks the title, and reads the registry back
     (`dx_installed`/`dx_failed`/`dx_reboot_pending` in STATUS). **Half-Life
     asks for 7.0 (`_redist\DirectX7`), not 6.1**: the Voodoo 2's 3dfx 3.02.02
     kit is a DirectX 7 driver, and under 98 SE's own 6.1a Direct3D offers only
     the RGB emulator (D3DPROBE, .243, 2026-12-15). **Never let a
     1997-99 game's own installer add DirectX** - stage the redist instead.
     **And never make the run line a vendor DXSETUP.EXE** (measured in the
     Win98 build VM): DX 6.1's knows only `install`/`reinstall` (runtime AND
     Microsoft's display + sound drivers, with message boxes), `restore` and
     `unattendedcore` - `/silent` exits -1 and installs nothing, and
     `unattendedcore` calls `ExitWindowsEx(EWX_REBOOT)` when setup wants a
     restart, which a 9x runtime install always does. The run line is our
     `DIRECTX\DXCORE.EXE` (`agent/tools/dxcore.c`): the same DirectSetup call,
     runtime only, answers its questions with no UI (never yes to a driver or
     a restart) and exits; log `%TEMP%\DXCORE.LOG` on the box.
     **DirectSetup never runs from the share (DXCORE 2):** DX7's cannot install
     from a UNC path, so DXCORE copies its folder to
     `%TEMP%\DXCORE.TMP\DIRECTX` and runs the copy from inside it. It copies
     exactly the files **`DIRECTX\DXCORE.LST`** lists - Win98's client drops
     long SMB reads here (error 55) and a listing open at that moment just
     ENDS, which once made 771 of 1,463 files look whole. **Regenerate the list
     whenever anything in a DIRECTX folder changes**
     (`python3 scripts/fleet/dxmanifest.py write <folder>`; `check` verifies,
     and so does the validator): DXCORE refuses a stale or missing one. **Keep
     the folder named `DIRECTX`** - DX 6.1's DSETUP32 finds its files only under
     a folder of that name (-8 otherwise) - and `redist.txt` under 4096 bytes,
     or the agent reads none of it.
     `agent/shared/dxprereq.h`, `tests/native/test_dxprereq.c`,
     `tests/python/test_dxprereq.py`.
3. **THE ICON, and ship it INSIDE THE TREE.** Auto-resolution is a fallback, not
   a plan: it cannot separate a title's several launchers (Red Alert 2 from
   Yuri's Revenge; Half-Life's five mods all reaching `hl.exe`), and it picks
   wrongly on its own — Counter-Strike resolved to `hl.exe` and wore the
   Half-Life lambda; System Shock 2 resolved to `clokspl.exe`, a CD-Cops loader.
   **Give the third field explicitly for every shortcut**, pointing at an `.ico`
   or an exe **inside the staged tree**, so the artwork deploys with the game
   and a fresh box gets it with no extra step. If a title ships no icon, make
   one from **the game's own art** (Carmageddon 1: Max Damage from its pratcam
   FLI; Serious Sam: its menu-logo texture) — never the emulator's. **An icon
   XP can draw is an `.ico` with BMP entries**: a Vista PNG-only `.ico` (every
   GOG one, and anything Pillow writes without `bitmap_format='bmp'`) and an
   exe with no icon resource both show a blank page on XP while the path
   resolves fine. The validator fails both since 2026-09-28. **Windows 9x
   needs an image of 24 bits or fewer**: a 32-bit-only `.ico`, which every XP
   box draws, is the generic MS-DOS icon on Win98 (measured on `.243`,
   2026-09-29; 8- and 24-bit drew). The validator fails it for a `max_os
   win9x` shortcut. Replacing a
   broken icon? **Give it a new filename** — the shell caches icons by path.
4. **`install.reg`** for every registry key the game needs — CD-check
   satisfaction, install paths, video config. **`REGEDIT4`** merges everywhere;
   `Windows Registry Editor Version 5.00` is XP+ only and does nothing at all,
   silently, on Win9x.
   **Until agent 1.90.0 no Win9x box merged ANY `install.reg`**: GAMESYNC's
   `regedit` launch failed on Win98 with error 0. It now starts
   `%windir%\REGEDIT.EXE` on the 8.3 path, then reads every value back and
   writes whatever regedit did not land, loudly (`agent/shared/regmerge.h`).
   **A per-INSTALLATION value cannot live here** — install.reg is copied
   byte-identically to every box, so a network serial or machine GUID must be
   generated on the box by the launcher (see Red Alert 2).
5. **Fullscreen**, set in the tree — and a resolution the box's monitor
   actually supports.
   **Unreal Engine titles: never stage the installer's `User.ini`.** Epic's
   setup writes one holding only its wizard's `[WindowPositions]`, and UE1/UE2
   build `User.ini` - every key and mouse binding, in `[Engine.Input]` - from
   `DefUser.ini` ONLY when it is missing. UT2004 shipped that stub and on
   2026-09-29 rendered, joined the server and ignored keyboard and mouse on
   every box. Its launchers now re-seed a bindless `User.ini`
   (`ue_userini_seed()` in `stage-fleetres.py`); the validator fails the stub.
6. **Relocatable** — no absolute paths assuming the machine it was built on.
7. **Multiplayer patched to the version our servers run**, and LAN proven on two
   machines if the title has it.
8. **Check the PE subsystem of every binary**: `SubsystemVersion >= 6.0` is
   Vista-only and **XP's loader refuses it before a single instruction runs**.
   GOG and re-release repacks are the usual offenders — SiN Gold shipped one and
   was unloadable on every XP box. `pescan.py` in the ops scratchpad sweeps a
   whole tree.
9. **Run the validator**: `python3 scripts/validate-staged-library.py` must
   report 0 failures.
10. **Deploy it and look at the desktop.** The icon must be real and the icons
    must sit tidily in the wallpaper's bay. A staged title whose shortcut is a
    generic white page is not finished.
11. **Curate it for the LAN party voting site.** The site friends use to vote
    on LAN-party dates and games (private repo `retro-agent-private`,
    `lanparty/`) builds its game list from this library, and its build
    **fails on a title it has no curation entry for**, so a new title is
    missing from the vote until someone adds one to
    `lanparty/catalog/curation/*.json` (name, LAN status, mods, fleet server),
    runs `python3 catalog/build_catalog.py` and redeploys. Since 2026-11-26 it
    also needs the title's **popular mods** researched into
    `lanparty/catalog/mods/*.json` (with sources; an empty list plus a note is
    right for a game with none): friends pick those mods at sign-up, and the
    build fails on a title without that entry too. Both contracts are in
    `lanparty/catalog/README.md`.

**Then push it to every connected box** — a title staged but not deployed is
half done.

## Prove the Library Is Deployable — run the validator (REQUIRED)

**A staged library is only worth the promise it keeps: that the agent can move a
title onto a brand-new machine and it simply works.** Every way we have broken
that promise was **silent** — the defect appears on a box, hours later, with
nothing pointing back at the library.

```bash
python3 scripts/validate-staged-library.py          # full report
python3 scripts/validate-staged-library.py --quiet  # only problems
python3 scripts/validate-staged-library.py --json   # for tooling
```

Exit 0 means every title satisfies the contract. **Run it before any imaging
run, after any change to `Games-Library/`, and as the last step of any staging
work.** `tests/test_staged_library.py` runs it in the suite (suite [6]) and
SKIPS loudly when the share is not mounted, because a silent skip would let the
library rot unnoticed.

What it catches, each of which really reached a box:

| check | the silent failure it prevents |
|---|---|
| `launch.txt` names a file in the tree | no shortcut is made and nothing says why |
| every data line inside the **1023-byte** read | comments above the data push a line past the agent's read and that game silently loses its shortcut |
| no `(` or `)` in a launcher filename | unlaunchable through the agent, fine from a desktop double-click — so it survives human review |
| an explicit icon path resolves | a typo degrades quietly to the auto-resolved icon, i.e. exactly the wrong artwork the field exists to prevent |
| `install.reg` dialect | `REGEDIT4` merges everywhere; `Windows Registry Editor Version 5.00` is XP+ only and does nothing at all on Win9x |
| DOSBox conf sets `fullscreen=true` | all staged games must run fullscreen |

**Deploy-blocking problems are `FAIL`; everything else is `warn`.** That line is
deliberate — a validator that cries wolf trains people to ignore it, and the
REGEDIT5 check was demoted to a warning for exactly that reason once it was
confirmed valid on the whole current fleet.

## "Staged Games" — the term, and what it guarantees (REQUIRED)

**A game is STAGED when it can be moved onto a retro PC by the agent and simply
work — no installer, no wizard, no operator at the keyboard.** When the user says
"staged games" they mean exactly this, so do not read it as "copied" or
"available on the share".

Staging lives in `\\192.168.1.122\files\Files\Games-Library\<Title>\`. A title is
staged only when ALL of the following are true:

1. **The whole tree is there**, already installed — the state the game is in
   *after* its installer has run, not the installer itself.
2. **`launch.txt`** names what to run: `<relative exe or .bat><TAB><display name>`.
   ONE SHORTCUT PER LINE — Red Alert 2 lists both the game and Yuri's Revenge;
   `#` comments and blank lines are ignored. The agent makes a desktop shortcut
   from each line, so a title whose second entry is missing loses half itself
   silently.
3. **`install.reg`** carries every registry key the game needs (install paths,
   CD-check satisfaction, video config). The agent merges it after copying.
   A game that only works because a registry key happens to exist on the box
   that built it is NOT staged.
4. **It runs from any path** — no absolute paths baked into config that assume
   the machine it was installed on.
5. **DOS titles carry their own DOSBox** and a `Play <Game>.bat` that `cd`s into
   `DOSBOX\` first, so the conf's relative `mount C ".."` resolves wherever the
   tree lands. Carmageddon, System Shock, Descent and Redneck Rampage all follow
   this one pattern - do not invent a second.
6. **Multiplayer titles are patched to the version our servers run.** UT99's
   server is OldUnreal 469e and SSE2 boxes get the 469e client. **A retail 436
   client DOES join it** (measured two-box 2026-08-30: the join is a version
   handshake and the server sets `MinClientVersion=432`), so the
   `UnrealTournament436` tree is the UT99 client for every box without SSE2
   (469e dies with #UD there) and for Win98 - the "436 cannot join" line that
   stood here was an inference nobody had measured; both `requires.json` notes
   carry the evidence. See `Games-Library/_patches/README.txt` for what is
   applied and what still needs a Windows box.
   **Every staged title must be at its highest available patch, and the agent
   must install patches for staged games (user directive 2026-09-30)** - the
   register, how a patch reaches a box today and what the agent still lacks
   (per-box build reporting and drift detection) are in
   [`docs/staged-title-patches.md`](docs/staged-title-patches.md).

**Support directories in the library root start with `_`** and are NOT games:
`_desktop/` (fleet wallpapers), `_patches/` (the patch record), `_priority.txt`
(copy order). The agent skips `_`-prefixed directories — before it did, every
machine copied 26 MB of wallpaper as if it were a title.

**The goal is to keep growing this set.** Every game added to the library should
be staged to this standard, because the whole point is that a freshly imaged
machine gets its games with nobody touching it. A title that needs a manual step
is not finished — record what it needs in `_patches/README.txt` rather than
leaving it looking done. The two that currently need their disc mounted (System
Shock 2, Diablo II) say so in their trees.

## Repository Context

This repo was extracted from the `nsc-assistant` monorepo. The dashboard, MCP server, and OpenClaw agents remain in `nsc-assistant`. This repo contains only the agent binaries, Python client library, provisioning scripts, and documentation.

The `nsc-assistant` dashboard still imports the Python client (`shared/retro_protocol.py` and `shared/retro_discovery.py`). Those files are duplicated here as `client/`. When modifying the protocol, update both repos.

## Build & Deploy

### Versioning (REQUIRED)

**ALWAYS bump the version when you build a new `retro_agent.exe` or
`retro_chat.exe`.** The version comes from the **highest git tag matching `v*`**;
the Makefile injects it into the binary via `-DAGENT_VERSION`. A build that
carries the *previous* version's tag is a broken build — never ship one.

- **Preferred:** `make release` — bumps the tag, builds, and uploads (binary +
  `.ver` sidecar) in one step. Patch bump by default; `make release BUMP=minor|major`.
- **Manual build:** `git tag vX.Y.Z` **before** `make` (the tag must exist at
  build time so it's compiled in). Verify with `SYSINFO` (`agent_version`) or by
  reading the sidecar `.ver` after publish.

Bump rule: **new command or feature = minor bump; bug fix = patch bump.** Major
is reserved for protocol-breaking changes.

> **Check `git tag -l 'v*'` before you build.** The Makefile takes the *highest
> existing tag*, so a clone with missing tags compiles an **older** version
> number onto newer source. On 2026-08-11 this clone's tags stopped at `v1.9.2`
> while the source was `v1.25.1` — a bare `make` would have stamped 1.9.2, and
> because auto-update pulls on version **inequality** (not "remote is newer"),
> publishing it would have downgraded every box on the fleet. Guarded by
> `tests/python/test_agent_version.py`; if that test fails, create the missing
> tag rather than editing the test.

### Publishing builds to the share (REQUIRED)

**Any time you build a new `retro_chat.exe` or `retro_agent.exe`, immediately
publish it to the SMB share so the fleet auto-updates.** A build that isn't on
the share reaches no machine.

**Canonical deploy location** — the **latest pointer**
`\\192.168.1.122\files\Files\Utility\Retro Automation\retro_agent.exe` is exactly what
every agent's auto-update reads. (Chat client: `…\retro_chat.exe`.)

> **THE FOLDER MOVED on 2026-12-31**, from the share root (`Utility\Retro
> Automation`) to `Files\Utility\Retro Automation`; agent 1.107.0 is the first
> that reads the new place, and it rewrites stored `UpdatePath`-style values
> itself. A small **stub** stays at the old path, frozen at 1.107.0, so a box
> that was switched off can still update. **Publish only to the new path; never
> add to the stub.** `python3 scripts/fleet/share-move-status.py` lists the boxes
> that have not moved yet; delete the stub when it lists none that matter.
> The rest of the root `Utility` followed on 2027-01-01: `Drivers`, `host-backup`
> and `BQ Level 2` are now under `Files\Utility\` too. Only the stub is left at the
> root; put nothing new there.

> **This path is hardcoded in the agent (`agent/shared/sharepath.h`) and a share
> rebuild WILL silently kill fleet-wide auto-update.** It happened on 2026-08-11:
> the rebuilt share had no `Utility\Retro Automation\` at all (the folder's place until 2026-12-31), so every box was
> stranded on whatever binary it already had, with no error anywhere. **After any
> share rebuild, recreate this directory first** (latest pointer + `.ver` sidecar
> + `retro_agent/` archive + the chat pair) and confirm with a `dir`. A box with
> the share mapped can restore it: `copy` from `C:\RETRO_AGENT\retro_agent.exe`
> and `UPLOAD` the `.ver` files.

Publish **three** things for each build:
- the **latest pointer** — `…/Retro Automation/retro_agent.exe` (what auto-update
  reads),
- a **versioned archive** copy — `…/Retro Automation/retro_agent/retro_agent_vX.Y.Z.exe`
  (for rollback), and
- a **`.ver` sidecar** — `…/Retro Automation/retro_agent.exe.ver`, a plain-text
  file containing just the **bare** version string that matches `AGENT_VERSION`
  (e.g. `1.6.0`, no `v` prefix). Auto-update reads this to decide whether to pull
  (see below), so it **must** be updated in lockstep with the latest pointer.
  (Chat client sidecar: `…\retro_chat.exe.ver`.)

**Auto-update decides by VERSION, not size.** On startup the agent compares its
compiled `AGENT_VERSION` against the share's `retro_agent.exe.ver`; a mismatch
triggers a pull. It falls back to the old **file-size** comparison only when no
`.ver` sidecar is present. So a version bump **always** propagates — even when the
rebuilt binary is byte-for-byte the same size. (Previously the agent compared size
only, so a same-size bump silently failed to propagate — this is why the `.ver`
sidecar and the "always bump" rule are mandatory.) A distinct remote version is
attempted at most once (`HKLM\Software\RetroAgent\LastUpdateVer` guard), so a
mispublished `.ver`/`.exe` mismatch can't loop the fleet — but keep them in sync.

#### ⚠️ WRITE THE `.ver` SIDECAR **LAST** (ordering invariant, not style)

Publish in this order, whichever route you use: **versioned archive → latest
pointer → `.ver` sidecar.** Auto-update compares the agent's compiled version
against the sidecar and pulls on **inequality**, so while `.ver` still names the
OLD version every box compares equal and correctly declines to pull. There is
then no instant at which a box can fetch a binary whose version disagrees with
the sidecar. Writing `.ver` first opens exactly that window.

#### ⚠️ THE DEV HOST HAS **TWO** MOUNTS OF THE SAME SHARE — one is read-only

"the share is read-only from the dev host" is half true, and the half that is
false costs an hour. Both of these are the same SMB share:

| path | how | access |
|---|---|---|
| `/mnt/retro-share` | CIFS from `/etc/fstab`, with an explicit **`ro`** flag | **read-only** — a `cp` here fails with *Read-only file system* |
| `/run/user/1000/gvfs/smb-share:server=192.168.1.122,share=files,user=voidsstr` | gvfs (the GNOME "mapped network drive") | **read-write** (verified by write → read back → delete) |

So a host-side `cp` **does** work — through the gvfs path, not `/mnt`. Read
through `/mnt/retro-share` (it is fine for that and always present); write
through gvfs. **The gvfs mount is per-login-session**: it exists because the
user is logged into a desktop, and it is absent in a headless, `systemd`-run or
freshly-rebooted context. Do not build anything that depends on it silently.

`/etc/cifs-retro-share.creds` is root-only, and sudo needs an interactive
password on this host. **`smbclient -A` IS available, though** — the NAS
credentials are vaulted as `fleet-nas-192-168-1-122-user` /
`fleet-nas-192-168-1-122-password`, so a headless session can write an
auth file from the vault and publish with no gvfs and no fleet box.
Verified 2026-08-31. (This paragraph used to say the route did not exist,
which stranded a headless agent that had a proven library fix and nowhere
to put it.)

> **⚠️ BUT `smbclient put` STAMPS THIS NAS `Oct 31 2007`.** Measured
> 2026-08-31: correct time-of-day, nineteen years stale, on every dialect.
> GAMESYNC's resume test has been size **AND** mtime since v1.62.0, so a
> **same-size** edit published this way is skipped on every box, silently,
> with `state=done` and `failed_files: 0`. A size-changing edit is safe.
> After publishing through smbclient, **verify the file actually landed on
> a box**, or publish through gvfs/a fleet box when the edit keeps its size.

Three ways to publish, in order of preference:
1. **Host-side `cp` via the gvfs mount** (above) when that mount is present —
   simplest, and lets you `md5sum` the published file directly afterwards.
2. **`make release`** (in `agent/tools/` for the chat client, `agent/` for the
   agent) — bumps the version tag, builds, and uploads both. Needs `SMB_CREDS`
   set in the Makefile.
3. **Via an online fleet agent** — the fallback that always works, and the one
   to use when gvfs is absent: build, then `UPLOAD` the binary to a machine
   (e.g. `C:\RETRO_AGENT\retro_chat.exe`) and `EXEC cmd /c copy /Y` it to the
   share's latest pointer **and** the versioned path.
   **`NETMAP` first — do not assume the box has the share mapped.** On
   2026-08-30 `.171` answered `net use` with "There are no entries in the list"
   and `Z:\Utility\Retro Automation` did not exist; one
   `NETMAP \\192.168.1.122\files Z:` fixed it. The `Z:` drive is a
   convention, not a guarantee.

**Verify the post-condition from the host**, never from "1 file(s) copied":
`md5sum` the local build against BOTH published copies, `cat` the `.ver`, and
`strings <published exe> | grep -x <version>` so the binary itself confirms the
version you think you shipped.

**Publish through gvfs, then verify through `/mnt`.** That is not just faster
than the fleet-box route — it is a *better* check, because you read the bytes
that actually landed back over a **different mount than you wrote them through**.
The fleet-box route can only tell you a copy command returned.

Also commit the rebuilt binary to git (`agent/tools/retro_chat.exe` is tracked).
The fleet picks up the new build on each machine's next agent restart/reboot.

> The Retro Chat **brain/daemon** (`scripts/retro_chat_brain.py`,
> `retro_chat_daemon.py`) are server-side Python — they do **not** ship to the
> fleet, so changing them needs no share publish (just restart the systemd
> services: `systemctl --user restart retro-chat-brain retro-chat-daemon`).

### Windows Agent

```bash
cd agent && make clean && make
# Output: agent/retro_agent.exe

# Upload to SMB share (distribution point for all retro machines)
curl --upload-file agent/retro_agent.exe -u YOUR-CREDS \
  "smb://YOUR-SERVER/files/Files/Utility/Retro%20Automation/retro_agent.exe"
```

`make release` — bumps patch version, tags, builds, uploads to share in one step. `make release BUMP=minor|major` for minor/major bumps.

After building the agent, also rebuild the `nsc-assistant` dashboard (it embeds the agent binary for the "Update Agent" button):
```bash
cd /home/voidsstr/development/nsc-assistant && docker compose up -d --build dashboard
```

#### Dual-boot swap gotcha (discovered on .124)

Some fleet boxes are **Win98/XP dual-boot**, and the running XP agent binary can
live on the **C: (Win98) volume** even though `%SystemDrive%` is **D:**. Do not
assume the exe is under `%SystemDrive%`.

- Confirm the running exe path before swapping:
  `EXEC wmic process where "name='retro_agent.exe'" get ExecutablePath`.
- **You cannot overwrite a running exe on Windows.** Either move-aside then copy
  (`EXEC cmd /c move /Y retro_agent.exe retro_agent.exe.old & copy /Y new.exe retro_agent.exe`),
  or just let auto-update do the swap on next restart.
- **Use `RESTART` (agent v1.20.0+) for a remote agent restart, never `QUIT`.**
  Nothing supervises the agent on Win9x — the `RetroAgent` Run key only fires
  at logon — so a bare `QUIT` takes the box off the network until someone
  walks over to it. `RESTART` writes and spawns a detached relaunch batch
  *before* stopping. (Pre-1.20.0 shutdown also left the alt listener `:9897`
  bound, so a quit agent kept ACCEPTING connections while answering nothing —
  the box looked reachable but was unusable. Both fixed in 1.20.0.)
- **To restart the running agent, use `EXEC` + a detached batch, not `LAUNCH`**
  (on .124 `LAUNCH` returns a PID but does not actually execute the child): EXEC a
  `.bat` that does `taskkill /f /im retro_agent.exe` then `start "" …\retro_agent.exe`
  — the orphaned batch survives the agent's death and relaunches it. Same trick
  runs GUI games (`EXEC cmd /c cd /d "<dir>" ^&^& start "" game.exe …`).

### EXECW — bounded long-running commands

`EXEC` has a fixed 60s timeout. **`EXECW <seconds> <command>`** runs the same
hidden-capture exec with a caller-chosen timeout (clamped to 15 min) and
tree-kills the child on timeout (marker: `[EXECW: timed out, process tree killed]`).
Use it for slow steps (game/benchmark launches, installers) instead of the
`LAUNCH`+sleep+reconnect+kill dance. Added in v1.6.0.

### Linux Agent

```bash
cd agent-linux && make clean && make
curl --upload-file agent-linux/retro_agent_linux -u YOUR-CREDS \
  "smb://YOUR-SERVER/files/Files/Utility/Retro%20Automation/retro_agent_linux"
```

## Hardware Capability Gate — only deploy a game a machine can RUN (agent v1.71.0+)

**GAMESYNC now decides, per title, whether this machine can actually run it, and
skips the ones it cannot.** The fleet spans a 1999 Pentium III with a Voodoo and
a 2011 Sandy Bridge quad; copying the whole library onto every box spent an hour
of SMB1 bandwidth on titles that then launched into a black screen.

Full docs: [`scripts/gamegate/README.md`](scripts/gamegate/README.md).
Authoring a title's requirements: [`scripts/gamegate/SCHEMA.md`](scripts/gamegate/SCHEMA.md).

### The split — by where the work can physically run

A Pentium III cannot call a language model; the dev host's RTX 5090 cannot see
inside a fleet box.

- **Agent (C):** `HWPROFILE` collects the machine (below), and
  `agent/shared/gamegate.h` carries the **deterministic rules**, so a freshly
  PXE-imaged box gates its own GAMESYNC before any host tool has seen it.
- **Host (Python, `scripts/gamegate/`):** plans the whole fleet, escalates
  **only** the borderline band to ollama (or to SPARK when ollama is off, user
  rule 2026-12-23), caches every verdict in
  `~/.retro-fleet/gamegate.db`, and publishes
  `<library>\_gamegate\<profile_hash>.txt` which the agent prefers when present.
- The two rule copies are pinned together by `tests/python/test_gamegate_mirror.py`,
  which **compiles the C header** and compares every answer against the Python one.

### Rules decide alone wherever they can; only MARGINAL reaches the LLM

| | |
|---|---|
| **hard NO** | OS floor unmet, a required CPU instruction absent (a missing SSE2 is `#UD`, not "slow"), a GPU **two** whole feature levels short |
| **MARGINAL** | within **25%** of a published minimum, or a GPU **exactly one** level short — the only band an LLM ever sees |
| **RUN** | everything met |

A gate that phones an LLM to conclude "a Pentium III cannot run Doom 3" is a bad
gate. `tests/native/test_gamegate.c` asserts the obvious cases stay obvious.

**Model: `qwen3:14b`** — 5/5 strict JSON, 4/5 agreement, 0.4 s median on the
5090. `qwen3.6:27b` returns an **empty response** under schema `format` (0/5) —
do not re-try it. `gemma4:26b` matches accuracy at 45 s and emits nonsense
confidences. `qwen2.5-coder:7b` is fast and confidently wrong. A malformed reply
is retried and then **the deterministic verdict stands** — it is never allowed to
become "run", which would make a broken model the most permissive gate on the
fleet, invisibly.

### FAIL-OPEN, by explicit decision

**Absent data never blocks a title** — no `requires.json`, an unparsable one, a
field omitted, an unclassifiable GPU, an unmeasurable clock: all deploy. The gate
blocks only on **positive evidence**. Fail-closed would produce a box that
silently receives no games and says nothing about why. Every skip is logged with
its limiting factor and both numbers, and `GAMESYNC` status gained
**`titles_gated`**, counted separately from `titles_skipped` (which means "did
not fit on the disk" — different fact, different follow-up).

**Kill switch:** `HKLM\Software\RetroAgent\GameGate` = `0` restores
copy-everything.

**"Absent" means NOT THERE - never "could not read it" (agent 1.97.1).** The
published `_gamegate\<hash>.txt` is the only place the operator's overrides
live (`.243`'s curated "not wanted" lines), and the local rules cannot see them.
Until 1.97.1 a read that FAILED (SMB error 53) also read as "not published": on
the W98BUILD VM that run planned 18,104 MB - every title ejected from that
profile - and GAMESYNC never deletes. Now only file/path-not-found falls back
to the rules; any other failure is retried 5x and the run **refuses** ("NOT
SYNCING: the published gate verdicts could not be read") before anything is
copied (`agent/shared/verdictread.h`). Verified on XPBUILD with `library=` in
`gamesync.ini` pointed at a dead host: `UNREADABLE after 5 tries (error 53) -
refusing`, 0 MB copied.

**Two more ways a box loses its published verdicts (2026-10-01, .243):**
- **The profile hash includes the PANEL size, and with no EDID the panel IS the desktop mode** - so
  changing the resolution mints a new hash, the box finds no `_gamegate\<hash>.txt`, and GAMESYNC
  falls back to the local rules, which cannot see an operator override: `.243` went to 800x600x16
  and immediately started copying 18 GB, `RedneckRampage` ("not wanted on .243") first. After
  changing a box's desktop mode, carry its overrides with `<new hash>\t@follows\t<old hash>` in
  `scripts/gamegate/overrides.txt` and publish BEFORE its next sync.
  **RAM is hashed too (16 MB buckets), and so is everything else in the profile.** On
  2026-12-21 `.243`'s `MaxPhysPage=4000` (Windows held to the 64 MB the 430HX caches) made it
  63 MB and a new hash. The next sync planned 30 GB, and StarCraft ("not wanted") was copying
  when it was aborted. **After ANY change to what `HWPROFILE` reports** (RAM, the desktop mode on
  a box with no EDID, the GPU, the clock), run `python3 scripts/gamegate/publish_all.py
  --verify-only <ip>`: `0/N rows` means the box is about to sync with no curation.
- **The host planner measured the disk floor on C:**, while GAMESYNC writes to `GamesDir` (`.243`:
  E:, 64 GB free, C: 433 MB) - so the published file refused large titles the box has room for.
  The fetch now reads `GamesDir` (REGREAD) and measures that drive. **Rule verdicts are cached
  without free space in the key**: after a disk change, publish with `--refresh`.

### HWPROFILE — because SYSINFO cannot answer the question

`SYSINFO` reports no clock, no CPU vendor, no instruction set and no GPU at all,
and its RAM saturates at 2047 MB. `HWPROFILE` (`agent/src/hwprofile.c`) reports
CPUID vendor/family/model/stepping, the real clock (`~MHz`, or a timed TSC loop
on 9x), `GlobalMemoryStatusEx` RAM, the instruction-set bits, the **active**
display adapter's PCI ids + video RAM + driver version, OS level, DirectX, free
disk, a `disc_mount` capability, and a **`profile_hash`** that is stable across
reboots (hardware fields only, clock bucketed to 25 MHz and RAM to 16 MB) — that
hash is the cache key and the published verdict file's name.

> **⚠️ `VIDEODIAG.adapters[0]` IS NOT THE LIVE ADAPTER.** It enumerates every
> `Class\{4D36E968-...}\NNNN` subkey, so on any box that has ever had a card
> swapped its first entry can be a **stale registry key for hardware that is no
> longer fitted** — it has already caused one wrong report that a box had no
> video driver. `HWPROFILE` asks `EnumDisplayDevices` for the adapter
> `ATTACHED_TO_DESKTOP` and follows **its own `DeviceKey`**. Use `HWPROFILE` when
> you want to know what card is really driving the screen.

**Hardware T&L is the axis that separates this fleet, not VRAM megabytes.**
`.171`'s Intel 865G has 3D and no hardware T&L at all (`fixed`), `.124`'s
GeForce2 GTS has T&L and no shaders (`tnl`), and GeForce4 **MX** is `tnl` while
GeForce4 **Ti** is `sm1.x` — a DX7 part wearing a DX8 part's name.

### Capabilities are reported, never folded into the verdict

A GeForce2 will never grow a pixel shader; a box with no virtual disc mounter is
one installer away. Calling both "cannot run" tells the operator to give up
rather than to fix the box. So a missing **capability** (`disc_mount` today)
leaves the verdict alone: **the title still deploys**, only the shortcut that
needs it is suppressed, and the log names the remedy. This is live right now —
seven staged titles mount a disc image at launch and `.123`/`.246` have no
mounter, so on those boxes they have never worked and nothing said so.

**On Windows 9x a mounter has no service key (agent 1.105.1).** A WDM driver
there is a root-enumerated device, `HKLM\Enum\Root\<hardware id>`, with no
`Services\<name>` key. So up to 1.105.0, HWPROFILE said `disc_mount:false` on a
Win98 box with DAEMON Tools 3.47 installed and working, and GAMESYNC suppressed
every Win9x disc launcher's shortcut (seven live, 2026-12-16). DT 3.47 also
disguises itself there: its bus device is "PnP BIOS Extension" and its drive
"GENERIC DVD-ROM". Match the hardware id (`d347bus`), never a description.
Measured in a W98BUILD clone; tests `python/test_disc_mount_service_names.py`.

**DISCPREP: the agent mounts disc titles' images at startup (agent 1.106.0).**
User, 2026-12-19: *"have the agent identify at startup the games that require
daemon tools and mount those images"*. Once GAMESYNC is idle, the startup thread
reads every installed title's `requires.json`. A title needs a disc only when
`disc_mount` sits in a `requires_capabilities` array; the word in a note does
not count (Descent 3 has no disc check since its 1.4 patch, and its stale flag
was removed from the library the same day). On a **WinCDEmu** box it switches
AutoPlay off for CD drives and mounts each `_disc\` image that no drive already
shows. It checks each mount by the drive's label, ISO 9660 **or Joliet**:
Windows shows the Joliet one ("Max Payne", not MAX_PAYNE). WinCDEmu forgets its
mounts at every reboot, which is why this exists. **DAEMON Tools boxes are
report-only**: DT keeps its units' mounts and the launchers swap the disc. With
**no mounter on Vista+** it puts the WinCDEmu *driver's* signing certificate into
TrustedPublisher (`Files\Utility\System Tools\WinCDEmu-Sysprogs-driver.cer`,
which is NOT the installer's certificate) and runs `WinCDEmu-4.1.exe /UNATTENDED`.
Without that certificate the install stops at "Would you like to install this
device software?". XP and 9x are never auto-installed. `DISCPREP` reports,
`DISCPREP apply` acts; `DiscPrep`/`DiscPrepInstall`/`DiscPrepMount`=0 switch it
off; `DiscPrepBoot` holds the last pass. Verified on `.186` (Win7 x64): 12 of 12
images mounted by the startup pass, no AutoPlay window. **1.106.1: WinCDEmu on XP holds only
EIGHT drives** (`.124`: the 9th-11th read back and were gone ~30 s later), so on XP the boot mounts stop
at 5 counting what is already mounted, every mount is re-checked after 45 s (`MOUNT LOST` is a failure),
and DAEMON Tools wins when both mounters are installed, in the same order as the launchers. A box whose
shortcuts were suppressed for want of a mounter still needs `GAMESYNC RESET` +
`START` once it has one (below).

> **⚠️ "GAMESYNC re-runs every boot, so it returns by itself" — IT DOES NOT.**
> This section used to say that, and the code has never done it: the startup
> thread does `if (gs_file_exists(GS_MARKER)) { "already provisioned - idle";
> return 0; }` (`agent/src/gamesync.c`), so **on a provisioned box the boot-time
> sync does nothing at all**. A suppressed shortcut therefore stays suppressed,
> and a title newly added to the library never reaches a machine, until someone
> issues `GAMESYNC RESET` (clears the marker) and `GAMESYNC START`. That is what
> the "then push it to every connected box" step in the staged-game fix loop is
> for, and it is not optional — verified 2026-08-31 on `.243`, whose
> `gamesync.done` recorded a run that had seen 25 of the library's 46 titles.

**Requirements can be per-shortcut**, keyed on the `launch.txt` first column,
because a title's halves need different machines: BF1942's single player wants a
mounted disc while its LAN launchers check neither disc nor CD key.

### ONBOARD was REMOVED in v1.71.0

`ONBOARD`, `agent/src/onboard.c`, `provisioning/onboard.json` /
`gen_onboard.py` / `onboard.cmd` / `onboard_9x.bat` / `push_onboard.py` and the
`onboard-machine` skill are all gone. **GAMESYNC does the same work from the
staged library, which is the source of truth for what a game is** — the
onboarding list was a second hand-maintained inventory, so a properly staged
title still did not reach a box until someone remembered to add it, zip it and
push control files.

The hardware gating that made onboarding worth having did not go away, it got
much better: `set_capability_env()` exported four coarse booleans (`ONB_GPU3D`,
`ONB_CPUFAST`, `ONB_RAM64`, `ONB_RAM128`) from `wProcessorLevel >= 6` and a
substring search of the adapter name — it could not tell an 845 MHz Pentium III
from a 3.1 GHz Core i5, could not see a clock or video RAM at all, and treated a
Voodoo 2 and a GeForce 8400 GS as the same "has 3D" fact. That role is now
`HWPROFILE` + `requires.json`.

**`provisioning/retro_unzip.js` STAYS** — `provisioning/ddk/*.py` and the
`game-install` skill both stage and drive it. The `Onboarded` registry value is
simply ignored now; leaving it set does nothing.

### Desktop theme + icons are (re)applied on EVERY startup

The dark "hacker" system-color theme, the dossier wallpaper, and the parked-icon
layout are applied by the agent's **`retrowall` thread on every startup** (v1.8.0+,
`agent/src/retrowall.c`) — so a box keeps the
fleet look across reboots. It applies whatever the **retro-wallpaper skill** has
staged into `C:\retro-wall\`:
- `wall00..NN.bmp` → ONE wallpaper, picked to match the screen. **Rotation is
  DEAD** (2026-08-31): `retrowall` deletes `RetroWallRotate` from the `Run` key
  under **both** HKLM and HKCU, and renames `rotate_wall.exe` /
  `arrange_icons.exe` to `.superseded` so nothing can relaunch them. If no
  staged BMP matches the mode it takes the **smallest** one — it does *not*
  fall back to the rotator, which is what re-installed the Run key and reverted
  the desktop to the old background on every reboot.
- `retro_theme.reg` + `setsyscolors.exe` → dark green-on-black system colors
  (regedit writes `HKCU\Control Panel\Colors`, then `setsyscolors.exe` pushes
  them live via `SetSysColors` so it takes effect without a re-logon)
- ~~`arrange_icons.exe`~~ → **superseded, and must NOT be run** (see below)
- **the monitor never sleeps - the screensaver is what an idle box shows**
  (agent **1.96.0**, `agent/src/monpower.c`, decision `agent/shared/monpower.h`):
  every start sets the ACTIVE power scheme's monitor, standby and hibernate
  timeouts (AC and DC) to never and clears `SPI_SETPOWEROFFACTIVE`/`LOWPOWERACTIVE`
  on 98/XP. powrprof is **LoadLibrary'd** (98/XP: `ReadPwrScheme`/`WritePwrScheme`,
  Vista+: `Power*ValueIndex`). Compare first, read back; `MonitorPowerBoot` holds
  the last result, `MONPOWER` reports (`apply` = now), `MonitorNeverSleep`=0
  switches it off. Before it `.184` turned the monitor off at 20 min and `.243`
  at 15 min (standby at 20) under the 10-minute screensaver.

Each step is a **no-op if its asset isn't staged** — but the icon layout and the
theme are applied **regardless**, because neither needs a staged asset. Note the
apply call has to sit **above** `retrowall_apply_startup()`'s early returns:
both of those returns are the NORMAL path on a fleet box, so anything placed
after them runs on almost no machine while looking installed. The theme and the
screensaver were already caught by exactly that once.

### Desktop icons: AUTO ARRANGE is the fleet default (agent v1.73.0+)

**User requirement: "the icons are always auto arranged".** Only Windows' own
Auto Arrange delivers that, because the shell re-packs the desktop **itself**
on every event that scatters icons — a resolution change, a fullscreen game
exiting, a new shortcut, an Explorer restart. No agent pass, however frequent,
can win that race; it can only tidy up afterwards, which *is* the "the icons
keep moving" complaint. `gs_desktop_icons_apply()` (`agent/src/gamesync.c`)
sets it on every agent startup, after a `GAMESYNC`, and on demand.

**This SUPERSEDES the icon bay.** With Auto Arrange on, the shell packs icons
into its own grid from the top-left and **ignores `LVM_SETITEMPOSITION`
outright**, so the wallpaper's drawn bay cells are no longer used. The two are
mutually exclusive; exactly one runs, chosen explicitly:

| `HKLM\Software\RetroAgent\IconAutoArrange` | layout |
|---|---|
| **absent, or 1** | **Auto Arrange — the shell owns the layout (DEFAULT)** |
| `0` | legacy icon bay — the agent places each icon in a drawn cell |

**It is a SET, never a TOGGLE.** `FCIDM_SHVIEW_AUTOARRANGE` is a WM_COMMAND
**toggle**. Fired blindly it turns Auto Arrange *off* on a box that already had
it on — the exact inverse of the bug that once left icons in rows across the
top of the screen. So the toggle is posted **only when `LVS_AUTOARRANGE` is
clear**, the bit is read back afterwards, and `SetWindowLongA` is the fallback.

> **The fallback is load-bearing, not belt-and-braces.** Measured 2026-08-30:
> the shell toggle **silently failed on both `.171` and `.143`**. A
> WM_COMMAND-only implementation would have logged "auto-arrange turned on" and
> changed nothing on a quarter of the fleet — this project's recurring
> "reported success and was believed" shape. Always read the bit back.

**Persistence** is `HKCU\Software\Microsoft\Windows\Shell\Bags\<slot>\Desktop`
→ `FFlags`, a FOLDERFLAGS word: **bit 0 = `FWF_AUTOARRANGE`**, bit 2 =
`FWF_SNAPTOGRID` ("align to grid"). It must be **read-modify-written**, never
stamped: the fleet is not uniform — `.143` read `0x220` and `.171` read `0x224`
— so a constant would silently change align-to-grid on some boxes and not
others. **`<slot>` is the `NodeSlot` value on `HKCU\...\Shell\BagMRU`** — 1 on
the XP boxes measured (`.124`, `.110`; XP's `ShellNoRoam\BagMRU` root has no
`NodeSlot`), **4 on Win7 `.195`**. Until the fix below the agent hardcoded
`Bags\1`, so on `.195` it wrote to a key nothing reads.

> **THE DESKTOP MUST BE IN ICON VIEW, AND ON WIN7 THE AGENT TOOK IT OUT
> (found 2026-09-28 on `.195`).** 8 of 117 icons showed, one row, while
> `ICONARRANGE` said `"autoarrange":true,"icons":119`: the bag held `Mode=3
> LogicalViewMode=4 IconSize=16` — **List view**. The command IDs come from
> each Windows' own shell32 menus and they MOVE: `0x7051` is **Auto Arrange on
> XP and "List" on Windows 7** (Win7's Auto arrange is `0x7071`, which is "Help
> and Support Center" on XP). The agent posted `0x7051` on every NT box, so every
> boot on `.195` that found auto-arrange clear switched the desktop to List,
> logged "shell toggle did not take" and reported success. The fix
> (`agent/shared/deskview.h`): IDs are per **version** (a version whose menus
> were never read gets **none** — the style bit only); the bag slot comes from
> `BagMRU`; and a non-icon view is **repaired** live (the shell's own "Medium
> icons"/"Icons" command, then `LVM_SETVIEW`/style bits) and persisted
> (`Mode=1 LogicalViewMode=3 IconSize=48`, each read back) — only when it is
> not already icon view, so a settled box changes nothing. The `.133` finding
> below may be the same wrong-slot fault; its `NodeSlot` was never read.

> **THE REGISTRY ALONE IS NOT ENOUGH — the every-startup re-apply is what
> actually delivers the guarantee.** Measured on `.133` across a real power
> cycle: `FFlags` came back **`0x221`, bit 0 intact**, and the live listview
> style was nonetheless **OFF** — XP's shell did not honour the persisted bag —
> so the agent had to set it again at startup (`shell toggle did not take - set
> LVS_AUTOARRANGE directly`). Treat the bag write as a **backstop**, not the
> mechanism. It does survive an Explorer restart (measured separately on
> `.171`: `FFlags` stayed `0x225` and the live bit stayed on), which is the case
> it genuinely covers.

**Align-to-grid is left alone** in auto mode. The agent used to clear
`LVS_EX_SNAPTOGRID` only because its 103px row pitch walked icons out of the
bay's 80px cells; with the shell doing the packing that no longer applies.

**`scripts/retro-wallpaper/arrange_icons.exe` must never be staged or run.** It
parks icons bottom-right **and explicitly clears `LVS_AUTOARRANGE`**, so one
run turns the fleet-wide setting back off. `deploy_rotation.py` renames any
stale copy aside; the source carries a `SUPERSEDED` banner.

On demand: **`ICONARRANGE [auto|bay]`** — applies the layout now and returns the
**post-condition** (live style bit, persisted `FFlags`, icon count, screen mode,
**the bag path and slot it used, the live view and the persisted
`Mode`/`LogicalViewMode`/`IconSize`**) rather than `OK`, because a log line
saying we set auto-arrange is not evidence that auto-arrange is set — and
`autoarrange:true` in List view is not a usable desktop.

#### The icon layout is rebuilt ONLY when the desktop changed (v1.73.0)

`gs_run()` used to end with an **unconditional** arrange. GAMESYNC runs at
startup and the usual case is a fully provisioned box — every title skipped,
nothing copied, no shortcut created — so **every boot of every machine rebuilt
the layout for nothing.** That is what "the retro agent is rebuilding icons all
the time" was.

| what happened | rebuild? |
|---|---|
| a file was really **written** (not skipped by the size+mtime resume test) | **yes** |
| a `.lnk` **appeared** that was not there before, or was **swept away** | **yes** |
| explicit **`ICONARRANGE`** | **yes, always** — a manual request is deliberate |
| a sync that copied nothing and created no shortcut (the every-boot case) | **no** — logs `nothing changed - icons left alone` |

**Do not over-correct this.** A title genuinely redeployed *must* still arrange
— that is the staged-game fix loop, and a freshly deployed game whose icon never
gets placed is a worse bug than the churn.

Two counters that look obvious and are **wrong**, both guarded by tests:
- counting "`gs_copy_file` succeeded" — it returns success for a **skipped**
  file, so it is true on every run and measures nothing. The counter sits past
  the resume early-out.
- counting **shortcut writes** — `gs_make_game_shortcut()` rewrites a title's
  `.lnk` every pass. Only a link that was **not there before** changes the set
  of icons.

The second churn source was in the auto-arrange code itself: `LVM_ARRANGE` was
sent on every startup even when auto-arrange was **already on**. With the shell
maintaining the layout that achieves nothing and is visible churn, so it is now
sent only when the setting was just changed, or when forced.

**The gate REPORTS what it decided on (v1.75.0)** — a silent gate is an
untestable gate. Both the `done:` log line and `GAMESYNC STATUS` now carry
`files_written` and `shortcuts_changed`:

```
done: 35/37 title(s) copied, 0 skipped, 2 gated, 0 file error(s),
      0 file(s) written, 0 new/removed shortcut(s)
```

> **This instrumentation immediately found that the gate was defeated.**
> `gs_run()` then began with `gs_sweep_desktop()`, which moved **every** `.lnk` off
> the desktop — so by the time each title's shortcut is written nothing is ever
> "already there", every shortcut counted as new, and the gate was true on every
> box on every sync while reporting itself as working. Fixed in **v1.76.0**: the
> icon **set** is sampled before the sweep (`gs_desk_snapshot()`) and the net
> difference resolved at the end (`gs_desk_settle_lnks()`), so sweeping 81
> shortcuts and rewriting the same 81 is correctly *no change*.

**The sweep now runs LAST (agent 1.90.0).** Sweeping first left `.110` with two
icons where 97 had been for ~100 minutes while a CPU-starved run (a minimized
ioquake3 at 96%; GAMESYNC is idle-priority) sat at "enumerating library", and a
run that failed, was aborted or died left the desktop empty until a later one
finished. Shortcuts are now rewritten in place and `gs_sweep_unclaimed()` moves
only what was on the desktop at the start and was not put back - and only after
a run that considered every title (`agent/shared/deskset.h`). A stalled run says
why: `GAMESYNC STATUS` carries `since_progress_s`/`stalled_s`/`starved_s`/
`cpu_busy_pct` and the message reads `STARVED OF CPU: ...` when the CPU was
saturated (`agent/shared/gsstall.h`). Tests: `tests/python/test_gamesync_sweep_order.py`,
`tests/native/test_desk_sweep_order.c`.

**...and only after a run in which NO title failed (agent 1.97.1).** A title
that "finished with errors" never re-asserts its shortcuts, so the sweep took
them: an SMB outage on W98BUILD failed 65 titles and the end-of-run sweep moved
66 installed games' icons to `C:\retro-desktop-backup`.
`ds_run_may_sweep(aborted, listing_complete, titles_failed)` now refuses, and
the log says `desktop NOT swept: N title(s) finished with errors`.

**On Windows 9x a DOS shortcut is a `.pif` - claim THAT (agent 1.93.1).** Asked
to save `<name>.lnk` for a `.bat` or a DOS `.exe`, Win98's shell writes
`<name>.pif`. The run claimed the `.lnk` name, so the sweep saw every rewritten
`.pif` as unclaimed: on `.243` (2026-09-29) one sync moved all six game icons
to `C:\retro-desktop-backup` and reported `12 new/removed shortcut(s)` for a
desktop that should not have changed. The claim now names the file that really
exists (`ds_written_name()`). Any tool that looks for a game's shortcut on a
9x box must look for `.pif` too.

**VERIFIED ON HARDWARE (.171, agent 1.77.0, quiet library):**

```
nothing changed - icons left alone (0 file(s) written, 0 new/removed shortcut(s))
done: 37/38 title(s) copied, ... 0 file(s) written, 0 new/removed shortcut(s)
```

> **To see the gate suppress, the library must be QUIET.** It could not be
> observed doing so for a whole afternoon — every sync read `files_written=1`,
> which looks exactly like the defect below. It was not: four agents were
> editing `Games-Library` throughout, so a *different* file legitimately changed
> each pass. **You cannot measure "did anything change?" while something is
> changing.** Establish that a no-op was actually available before concluding
> the no-op path is broken.

**A steady-state box must report `0 file(s) written`.** A box reporting the
*same small non-zero count on consecutive no-change syncs* is announcing the one
realistic way this gate fails: a file whose mtime never stamps (SetFileTime
failing on an odd-attributed file, or coarser destination time granularity)
fails the size+mtime resume test **forever**, so every sync writes it, the gate
is always true, and the every-boot rebuild returns with nothing saying so. That
is the project's signature failure mode, and this line is what makes it
visible. Stage/refresh all of them
with `python3 scripts/retro-wallpaper/deploy_rotation.py <ip>` (it now also stages
`retro_theme.reg` + `setsyscolors.exe`). To fix a single box's theme immediately
without a restart: `python3 scripts/retro-wallpaper/apply_hacker_theme.py <ip>`
(`--revert` restores Luna).

## Using the Agent from an LLM

The retro agent is operated by LLMs through the Python client library in `client/`. An LLM connects to agents over TCP, sends commands, and processes responses — enabling autonomous diagnostics, software installation, hardware configuration, and GUI automation on retro PCs.

### Connecting

```python
import asyncio
from client.retro_protocol import RetroConnection

async def run():
    conn = RetroConnection('10.0.0.50', 9898)
    await conn.connect('retro-agent-secret', timeout=15.0)
    # ... send commands ...
    await conn.close()

asyncio.run(run())
```

When running from the `nsc-assistant` repo, use `from shared.retro_protocol import RetroConnection` instead.

### Command Patterns

```python
# Text command — returns string, raises RetroProtocolError on error
text = await conn.command_text('SYSINFO')

# Binary command — returns bytes (screenshots, file downloads)
bmp_data = await conn.command_binary('SCREENSHOT 0')

# Raw command — returns (status_byte, data_bytes)
status, data = await conn.send_command('EXEC dir C:\\WINDOWS')

# Upload — two-frame protocol (command + binary payload)
await conn.send_command('UPLOAD C:\\path\\file.reg', binary_payload=reg_bytes)
```

### LLM Diagnostic Workflow

A typical LLM-driven diagnostic session:

1. **Connect**: `RetroConnection(host, 9898)` → `connect(secret)`
2. **Assess**: `SYSINFO`, `VIDEODIAG`, `AUDIOINFO`, `PCISCAN` for hardware inventory
3. **Investigate**: `REGREAD` for driver config, `PROCLIST` for running processes, `DIRLIST` for files
4. **Fix**: Upload `.reg` files via `UPLOAD` + `EXEC regedit /s`, copy drivers from share via `EXEC copy`, apply `SYSFIX`
5. **Verify**: Re-run diagnostic commands, take `SCREENSHOT` to confirm
6. **Reboot** if needed (only with user approval — machines may require physical access)

### LLM GUI Automation Workflow

For installing drivers/software with a GUI:

1. Upload or copy installer to machine
2. `LAUNCH installer.exe` (never EXEC for GUI apps — it runs them hidden)
3. **Screenshot-click loop**: `SCREENSHOT 0` → analyze with vision → `UICLICK x y` or `UIKEY keyname`
4. Post-install cleanup: upload `.reg` to delete broken Run keys, shell extensions
5. `REBOOT` and verify with `VIDEODIAG`/`AUDIOINFO`

### LLM Fleet Management

```python
from client.retro_discovery import discover_retro_pcs

# Find all agents on the LAN
pcs = await discover_retro_pcs(timeout=3.0)
for pc in pcs:
    conn = RetroConnection(pc.ip, pc.port)
    await conn.connect(secret)
    # Run inventory, apply updates, check health
    await conn.close()
```

### Critical Rules for LLM Usage

- **One connection at a time** per agent. The agent is single-threaded. Close connections promptly.
- **EXEC = CLI only** (hidden, blocks, captures output). **LAUNCH = GUI only** (visible, returns PID). Mixing them hangs the agent.
- **Win98 shell escaping**: `<>` in `echo` commands are interpreted as redirects by `command.com`. Use `UPLOAD binary_payload` to write files with special characters instead.
- **FILECOPY delimiter**: `FILECOPY src|dst` (pipe, not space).
- **REGREAD format**: `REGREAD HKLM Path\\To\\Key` (root and path space-separated).
- **Screenshots are raw BMP**: Convert to PNG with Pillow before passing to a vision model or saving.
- **REBOOT/SHUTDOWN require confirmation**: These machines need physical access to recover. Never issue without explicit user approval.
- **⚠️ NEVER issue a bare `REBOOT` — use `scripts/fleet/safe-reboot.py <ip>`.** The
  fleet boxes **PXE boot FIRST**: that is how they get imaged. A plain reboot can
  be handed a fresh install offer and the machine **repartitions itself**, wiping
  the disk. `safe-reboot.py` arms the PXE boot hold first and refuses to reboot if
  it cannot. (`--reinstall` inverts it, to reimage deliberately.) This has really
  happened twice: a Gateway 550 lost an hour of provisioning on 2026-08-28, and a
  parallel session caused six reinstalls in an hour on 2026-08-29. The agent's
  `REBOOT` cannot know any of this — it just reboots.
- **Win98 RST crash**: Abrupt TCP disconnects crash Win98 Winsock. Always `await conn.close()` gracefully. Never kill connections to Win98 agents.
- **Never PROCKILL a FAULTED Win9x process** (one with an illegal-operation
  dialog up): in the Win98 build VM it froze the whole guest - most likely a
  held Win16Mutex - and the agent reset every connection (2026-12-15). Close
  the dialog instead (its OK button / `UIKEY RETURN`); a process that is merely
  spinning has been killed safely.

## A Modern Windows Box Is NOT Managed (agent v1.82.0+) (REQUIRED)

The agent turns a machine into a retro fleet box: theme, wallpaper, screensaver,
desktop icon layout, autologon, staged games, pinned resolutions. On a Win9x/XP/7
fleet box that is the product. On a **Windows 10/11** machine that runs the agent
only so the fleet can reach it — the copier host `.139` is exactly this — it is
vandalism, so the agent applies **nothing** to the host there.

**What still works on a modern box.** Everything that observes (`SYSINFO`,
`PROCLIST`, `SCREENSHOT`, `GAMEINDEX`, `HWPROFILE`, `LICSTATUS`, `SYSFIX check`,
`DISPLAYCFG get`), the chat/proxy path, hardware publishing, and the agent's own
auto-update. The general remote-control primitives are deliberately **left
alone** as well — `EXEC`, `UPLOAD`, `DELETE`, `REGWRITE`, `NETMAP`, `SERVICE`,
`REBOOT`. Those are the operator's own hands on their own machine; blocking them
would make the agent useless on the box it exists to reach and would stop nothing
the operator could not do by opening a shell.

**What is refused**, with the reason in the error rather than a silent no-op:
`GAMESYNC`, `GAMERES`, `ICONARRANGE`, `AUTOLOGIN`, `DRVUPDATE`, `DOSSTAGE`,
`WPALOAD`, `SYSFIX apply`, `DISPLAYCFG set`. The startup work — `retrowall`
(theme/wallpaper/screensaver/icons, including its 5-minute keep loop), the
`sysfix` auto-apply, and (since **1.83.1**) the **startup `GAMESYNC` thread** — does
not run at all. Until 1.83.1 only the `GAMESYNC` *command* was refused: the
startup thread provisions whenever `gamesync.done` is absent, which on a box that
was never meant to be provisioned is always, and it had copied 2.6 GB of the
library onto WHITEBEAST (Win11) before it was stopped on 2026-09-24. A new
startup path that changes the host must be added to
`test_startup_appliers_are_guarded` in `tests/python/test_hostpolicy.py`.

**1.83.2 closed the rest**, found by an audit of every startup/background path:
the **watchdog** (kills a "hung" fullscreen game and resets the display mode) and the
**chat-client updater** (installs and launches `retro_chat.exe`) are skipped too, and
`HWPROFILE` reports `host_policy: {modern, managed}` so **host-side tools ask the box**:
`scripts/gameindex/sync.py`'s favourites push had written into WHITEBEAST's own
`UnrealTournament.ini`. Deliberately still ungated: the agent's firewall exception
and replay of operator-stored `AUTOMAP` drive mappings. **Any new host-side tool that
writes to fleet boxes must skip `host_policy.managed == false`** (older agents greeting
`Win6.2`+ count as modern: that is the GetVersionEx shim on 10/11).

**To manage a modern box anyway**, set
`HKLM\Software\RetroAgent\ManageModernWindows` (DWORD) to `1`. Default absent
= hands off.

**Games only, for a SHARED modern PC (agent 1.100.0):**
`HKLM\Software\RetroAgent\ModernGamesOnly` (DWORD) = `1` lets `GAMESYNC` - and
only GAMESYNC - run on an unmanaged Windows 10/11 box. Titles go to `GamesDir`
(default `C:\Games`), their `install.reg`, GAMERES configs and Quake binds are
applied, and **every shortcut goes into one folder, `Public Desktop\Retro Games`**,
so all accounts see the games and nobody's own desktop changes. Skipped on such a
run: tool icons, wallpapers, the desktop-mode refresh raise, the desktop sweep
and the icon arrange; the user's own desktop is never scanned or written. The
startup thread still never provisions a modern box - start it with `GAMESYNC
START` (and `GAMESYNC RESET` to redo). `HWPROFILE` reports
`host_policy.games_only`. Made for `.139`. Tests: `test_hostpolicy.py` (games-only
block).
**Run the agent in the USER's session on such a box, not session 0.** `.139`'s
agent started from a "run whether the user is logged on or not" task: Vista+
session 0 has no monitor, so GAMERES saw a virtual 1024x768 "CRT" for a
2560x1440 panel. 1.100.1 makes a session-0 sync skip resolutions loudly
(`gs_session0_is_blind()`); the task is now `InteractiveToken` +
`HighestAvailable` at logon (elevated, so it can write the Public desktop and
HKLM). First sync there: 52 titles / 56.8 GB, 64 gated (the Win98 DOS packs,
`max_os win9x`), 0 failed, 105 shortcuts, GAMERES verify wrong 0.
**`.252` LIAM (Windows 10, 2026-12-05) - three traps setting one up:**
- **An UNELEVATED agent half-works and says little.** Started by hand, it ran at
  Medium integrity: its HKLM writes were silently VIRTUALIZED (no manifest, 32-bit)
  and it cannot create `Public Desktop\Retro Games`. Elevation needs ONE UAC
  click at the box (secure desktop: SCREENSHOT is black, UICLICK cannot reach it);
  the same `RetroAgent` logon task as `.139` (Interactive, Highest) then covers
  every later boot. `ModernGamesOnly` goes in with `reg add ... /reg:32`.
- **The elevated agent does NOT inherit the session's share login** - a linked
  admin token is a separate logon session: GAMESYNC refused with error **1326**
  reading `_gamegate\<hash>.txt`. Store the NAS login in the user's Credential
  Manager (`CredWrite`, target `192.168.1.122`, persist local machine) from a
  self-deleting script - NOT `AUTOMAP` (plaintext in HKLM, and the agent logs
  the first 80 chars of every command, which the share mirrors).
- **A small disk on a shared PC: curate with gate overrides**, not by hoping the
  300 MB margin is polite - `.252` had 12 GB free, so `overrides.txt` holds every
  title as `no` there except CounterStrike16. First sync: 7461 files / 852,761,555
  bytes = the library, 0 failed, 4 shortcuts in `Retro Games`, GoldSrc at the
  panel's 2560x1440; joined `:27015` and spawned on de_dust2 (Windows Firewall
  asks about `hl.exe` on first join - Cancel would write a BLOCK rule).
- **All 54 runnable titles now sync to `D:\Games` there (GamesDir, 1 TB disk), Doom 3 last.**
  Measured 2026-12-05: Doom 3, Halo and Halo CE (menu) fullscreen at 2560x1440. **Halo 2 needs
  GFWL**: the disc's redists are staged in `Games-Library\_patches\Halo2\redists`, and its
  launcher checked `System32` - on 64-bit Windows a 32-bit game's DLLs are in `SysWOW64`, so it
  refused with both installed (fixed on the share). With GFWL 1.0.6027 installed, Win10 then says
  "LIVE Gaming on Windows failed to initialize" - still OPEN. **Halo CE's co-op shortcut**
  (`-connect`) dies in `ucrtbase.dll` 0xC0000409 at the splash on Win10 26300 while the
  menu-only shortcut works - still OPEN.

**Every Windows 10+ PC gets ITS GAME ICONS IN A DESKTOP SUBFOLDER, never loose
(user directive, 2026-12-19).** Set such a box up with `ModernGamesOnly=1`, which
files every shortcut in `Public Desktop\Retro Games`. **Not** `ManageModernWindows=1`:
that takes the managed path, and the shortcuts land loose on the desktop like on a
fleet XP box. **`retro-autodeploy` syncs a games-only box since 2026-12-19**
(`host_policy.games_only`, d93ab9d2). Before that it skipped it as "not managed", so
a new title never reached `.252` without a hand-issued `GAMESYNC RESET` + `START`.
**Defender runs on these boxes and quarantines as the file is copied:** CS:S v34's
repack `DedicatedServer.exe` came out as `Trojan:Win32/CryptInject!MSR` and showed
up as `failed_files: 1`. A title that "finished with errors" gets no shortcut, so
the icon was missing too. The file was dropped from the library (it is not part of
the game). Read `Get-MpThreatDetection` before you retry a failed file on Win10.

**NEVER detect the OS with `GetVersionEx` here.** It reports **6.2 (Windows 8)**
on every 8.1/10/11 machine unless the EXE carries a manifest naming the newer
`<supportedOS>` GUIDs, and `retro_agent.exe` has no manifest at all — its only
resource is the icon. A `dwMajorVersion >= 10` test is therefore **FALSE on
exactly the machines this protects**: it reads as if it works, skins the box, and
the only evidence is somebody's wallpaper changing. `agent/src/hostpolicy.c` uses
`RtlGetVersion`, which is not subject to that shim. It is **LoadLibrary'd, never
imported** — `ntdll.dll` is not one of the eight DLLs proven to load on Win98SE,
and a static import kills the whole process at EXE load (see `ntdyn.h`).

Adding a new command that reconfigures the host? Set `reconfigures_host = 1` on
its row in `agent/src/handlers.c` — `handle_command` enforces the policy centrally
from that flag, and `tests/python/test_hostpolicy.py` pins the flagged set in both
directions.

## Agent Command Reference

### System Info
- **PING** — returns "PONG"
- **SYSINFO** — JSON: CPU, memory, OS, drives, uptime
- **VIDEODIAG** — video card, driver, PCI IDs, resolution, DirectX
- **AUDIOINFO** — audio device enumeration
- **SMARTINFO** — S.M.A.R.T. disk health
- **DISPLAYCFG** — display config and refresh rate (`set` is refused on modern Windows; `get` always works)
- **PCISCAN** — PCI device enumeration with vendor/device IDs
- **HWPROFILE** — the machine's stable hardware fingerprint as JSON: CPUID
  vendor/family/model/stepping, real clock, real RAM, instruction-set bits, the
  **ACTIVE** display adapter (PCI ids, video RAM, driver version — not
  `VIDEODIAG`'s possibly-stale `adapters[0]`), OS level, DirectX, free disk, a
  `disc_mount` capability, and a reboot-stable `profile_hash`. This is what the
  capability gate runs on; see the Hardware Capability Gate section.

### Execution
- **EXEC cmd** — run hidden, capture output, block until exit (60s timeout)
- **LAUNCH cmd** — run visible, return immediately with `{pid, command}`

### Process Control
- **PROCLIST** — JSON list of running processes
- **PROCKILL pid** — terminate process by PID
- **QUIT** — stop agent gracefully (for updates)
- **SHUTDOWN** — power off machine
- **REBOOT** — restart machine

### File Operations
- **DIRLIST path** — JSON directory listing
- **UPLOAD path** — upload file (two-frame: command + binary payload)
- **DOWNLOAD path** — download file (binary response)
- **MKDIR path** — create directory (recursive)
- **DELETE path** — delete file
- **FILECOPY src|dst** — copy file (pipe-delimited)

### UI Automation (Windows)
- **SCREENSHOT quality** — raw 24-bit BMP (0=full, 1=half, 2=quarter)
- **SCREENDIFF [FULL]** — dirty-tile delta vs the agent's previous frame (only
  changed 64×64 tiles; `FULL` forces a baseline). Real-time screenshots.
- **CLICKSHOT x y [right|dbl] [settle_ms]** — click, settle, and return a
  `SCREENDIFF` delta in ONE round trip (agent **v1.18.0+**). The real-time
  click→result primitive.
- **UICLICK x y [button]** — click at coordinates (left/right/middle)
- **UIKEY keyname** — send keystroke (uses MapVirtualKey scan codes).
  Named keys include the function keys, the navigation cluster, `TILDE`
  (the game console key) and `PRINTSCREEN` — the last is how you get a frame
  out of a game whose fullscreen surface `SCREENSHOT` cannot capture.
  Modifier combos work: `UIKEY CTRL+SHIFT+A`.
- **UIKEY refuses the keys that shut Windows down (agent 1.91.0+):** ALT+F4
  while the desktop/taskbar (or no window) has the focus, and any key but
  ESCAPE into the Shut Down / Log Off dialog, answer an error instead of
  typing (`agent/shared/uiguard.h`). Measured 2026-09-28: a sweep's ALT+F4
  meant for an unfocused game opened "Shut Down Windows" on `.124`, its next
  RETURN confirmed it, and the box restarted — with "Shut down" preselected it
  would have powered off. Keys go to the FOCUSED window, not the one you mean.
  **1.91.1** also refuses ALT+F4 / CTRL+C / CTRL+BREAK while the agent's OWN
  console has the focus - which it does right after a `RESTART`.
- **UIKEY TEXT:&lt;string&gt;** — **type a whole string**, character by character,
  via `VkKeyScanA` (so it handles shifted characters). This mode is easy to
  miss — it was in `input.c` for a long time before anyone found it, and was
  rediscovered only by reading the source while fighting a CD-key dialog.
  Use it for text fields instead of a chain of single `UIKEY` calls.

  > **⚠️ SYNTHETIC KEYBOARD INPUT DOES NOT REACH AN id TECH 3 MENU IN
  > EXCLUSIVE FULLSCREEN.** Measured on SoF2: at fullscreen 640x480 both
  > `UIKEY` per-character and `UIKEY TEXT:` landed *nothing*; relaunched with
  > `+set r_fullscreen 0`, the identical `UIKEY TEXT:` filled the field
  > immediately. **If a game ignores your keystrokes, run it windowed to do
  > the typing, then restore fullscreen** — do not conclude the key is wrong.
  >
  > Two further limits in that same menu, so you know when to stop trying:
  > a field may cap its length and not auto-advance; `TAB` can move a visible
  > highlight without moving text-entry focus; and **absolute `UICLICK` cannot
  > reach a menu whose cursor is driven by relative mouse deltas** rather than
  > the OS pointer (`+set in_mouse 0` does not change this). At that point the
  > honest answer is a physical keyboard, not more automation.
- **WINLIST** — JSON list of visible windows, each with its owning `pid`, plus
  `foreground` (hwnd, pid, class, title) — where a keystroke would land right
  now (agent **1.91.0+**). **A tool that types must check it first.**
- **GAMERES** — the monitor and the resolution every staged game is set to, as
  JSON: the EDID panel (name, native timing, physical size, LCD/CRT), the
  persisted **and** live desktop modes, the per-box `ResCapW`/`ResCapH`, **every
  mode the driver enumerates**, and the derived target (widescreen pair, 4:3
  pair, refresh, hor+ FOV, id Tech 2 and id Tech 3 mode indices, DOSBox
  `fullresolution`). Reports the post-condition, not `OK`.
  **`GAMERES APPLY [title]`** runs the pass now over every installed title, or
  one, and answers with how many values it CHANGED — a settled box must say 0 —
  plus the post-apply `verify` counts (`wrong` must be 0).
  **`GAMERES VERIFY [title]`** (read-only) answers, for EVERY installed title,
  whether it is actually set to the resolution it should get here: per config
  target `expected`/`found`/`ok` (`true`/`false`/`"absent"`), whether each
  launcher calls `FLEETRES.BAT`, the title's `target` and `engine_cap` where
  the engine is the limit. See "GAMERES VERIFY" below.
- **ICONARRANGE [auto|bay]** — apply the desktop icon layout now. Defaults to
  the box's `HKLM\Software\RetroAgent\IconAutoArrange` setting (absent = auto).
  Returns the **post-condition** as JSON — `autoarrange` (the live
  `LVS_AUTOARRANGE` bit), `fflags`/`fflags_autoarrange` (what is persisted),
  `icons`, `screen`, `bag`/`bag_slot`/`bag_slot_source` (which
  `Shell\Bags\<n>\Desktop` it read), `view` (`icon`/`list`/...) with
  `lv_style_type`/`lv_view`, `bag_mode`/`bag_logical_view_mode`/`bag_icon_size`,
  and `view_repaired`/`bag_view_repaired`/`view_still_wrong` — not `OK`. A
  settled box: `"view":"icon"`, both `*_repaired` false. Use it to verify a box
  rather than trusting the agent log. See "Desktop icons: AUTO ARRANGE is the
  fleet default".

> ### ⚠️ TRIAGE FIRST: IS THE MENU KEYBOARD-NAVIGABLE?
> **A menu that moves its own cursor by RELATIVE MOUSE DELTAS cannot be driven
> by the agent at all.** `UICLICK` sets an *absolute* pointer position, which
> such a menu simply does not follow — on Deus Ex an absolute click at
> `(513,508)` moved the in-game cursor to roughly `(10,230)`. `+set in_mouse 0`
> does not change this; it is not a setting, it is how the menu reads input.
>
> This one question predicts the outcome before you spend an hour on it:
>
> | | outcome |
> |---|---|
> | **Keyboard-navigable menu** | works first time — Descent 1, RA2/Yuri, Quake III, UT99, CS 1.6 |
> | **Relative-mouse menu** | **not automatable** — SoF2 (menu *and* CDKEY dialog), Descent 3, Deus Ex |
>
> So when a title stalls at a menu, ask whether it is keyboard-navigable. If it
> is not, **the honest answer is that it needs a human once** — to enter a CD
> key, capture a config, or set an option — after which the resulting file is
> staged and every box inherits it. More clicking will not get there, and
> saying so early is worth more than another hour of attempts.
>
> **Paired fact for id Tech 3 (Quake III engine and its forks):** those menus
> **ignore synthetic keyboard input in exclusive fullscreen and accept it
> windowed.** So for any typing step on that engine, relaunch with
> `+set r_fullscreen 0`, type, then restore fullscreen. Measured on SoF2:
> identical `UIKEY TEXT:` landed nothing fullscreen and filled the field
> immediately windowed.

For fast, real-time button-clicking installs (single box or many in parallel),
use the **`gui-install` skill** (`.claude/skills/gui-install/`): `FastUI` holds one
persistent connection and drives `CLICKSHOT`/`SCREENDIFF` deltas.

### Registry (Windows)
- **REGREAD root path** — read value or enumerate keys
- **REGWRITE root path name type data** — write value. **Five tokens.** The
  value name is its own argument, *not* part of the path, and the data comes
  last: `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\fxgpio Start REG_DWORD 1`.
  Folding the name into the path (`...\fxgpio\Start 1 REG_DWORD`) makes the
  agent **create a subkey** called `Start`, write a value named `1` into it,
  and still answer `OK` while the real value is untouched
  (`agent/src/registry.c:284`). **Always read the value back — never trust the
  `OK`.** Cost an hour on .171 (2026-08-28).
- **REGDELETE root path** — deletes a **KEY, recursively** (subkeys and all:
  `SHDeleteKeyA`, `agent/src/registry.c`). **It cannot delete a value** —
  pointed at the key that holds one (`Services\vcrmp\Diag` for a Diag switch)
  it erases the whole key: there the driver's flushed phase history AND every
  other Diag switch - including kill switches set for safety (`Disable`,
  `D3D=0`, `Accel2D=0`, `SliAA=0`), so one mistake silently re-arms them. A value:
  on NT `EXEC reg delete "<key>" /v <name> /f`; on Win9x a REGEDIT4 `.reg`
  with `"<name>"=-` under `[<key>]` (a `[-<key>]` line deletes the key). Read
  it back absent.

### Network (Windows)
- **NETMAP unc [drive] [user] [password]** — map network share
- **NETUNMAP drive** — disconnect mapped drive

### Hardware (Windows)
- **DRVSNAPSHOT** — capture driver configuration state
- **PCIRESCAN [force]** (agent **v1.83.0+**, Win9x only) — if a PCI device that has a driver
  installed has no live devnode, re-enumerate the PCI bus and report JSON (`missing_before`,
  `buses_reenumerated`, `missing_after`). The same check runs **at every agent startup** on Win9x
  (`agent/src/pcirescue.c`; `HKLM\Software\RetroAgent\PciRescue`=0 disables it). Found on `.243`:
  its Voodoo 2 answers config cycles but the BIOS leaves it unconfigured (BAR0 0) and Win98's
  boot-time enumeration misses it, and Glide on a BAR0-0 Voodoo maps it over RAM and kills the
  box. A re-enumeration after logon finds it, installs its driver and assigns BAR0 (0x09000000).
  **v1.84.3+:** the startup pass records its outcome in `HKLM\Software\RetroAgent\PciRescueBoot`
  and `PCIRESCAN` returns it as `last_boot`. Read that, not the log: on a 9x box running
  `retro_chat` the log used to rotate the whole boot away within ~2 hours (the chat long-polls
  are now logged once per connection).
- **POSTSKIP [apply]** (agent **v1.86.0+**, Win9x + the Compaq Deskpro 2000
  04/25/97 ROM only) — reports CMOS 2Dh bit 3 ("skip F1 message") as JSON
  (`applicable`, `state`, `skip_f1`, `checksum_valid`, `last_boot`); `apply`
  sets it now. The startup pass does the same on every agent start. Anywhere
  else it answers `applicable: false` and touches no port. **1.92.0:** with
  `HKLM\Software\RetroAgent\CmosIde2Type` set, the same one-write pass also
  holds CMOS 1Bh (the secondary IDE master type) at that value
  (`cmos_1b_before`/`_now`/`_want`), and after a start that had to restore it
  - with the disk not running under Windows - reboots once (`CmosIde2Last`,
  `CmosIde2Reboot`=0 to never reboot). Absent = 1Bh is never touched.
- **DRIVERS [STATUS|PLAN|UPDATE ...]** — `STATUS`/`PLAN` (agent 1.88.0): every device's driver
  state as JSON; `UPDATE [missing|generic|all] [dry] [retry]` (1.89.0, XP): install from
  the store, never 3dfx. See "Keeping every other driver current". Any other argument is
  the old class filter.
- **SYSFIX [check|apply]** — check/apply Win98 system fixes
- **MONPOWER [apply]** (agent 1.96.0) — the active power scheme's monitor/standby/
  hibernate timeouts (AC+DC, 0 = never), the live policy, the pre-Vista SPI power-off
  flags and `last_pass` as JSON; `apply` enforces them now (refused on a modern host).
- **QBINDS [title]** (agent 1.97.0) — the fleet's Quake key layout (WASD) as JSON, per
  in-scope gamedir (Quake1 `ID1`; Quake2Win9x `baseq2`; Quake2Complete
  `baseq2/ctf/rogue/xatrix`): `bindfile` (current/written/stale/missing/failed),
  `wasd_in_place`, whether `autoexec.cfg` reaches it (`exec`, `unbindall`, `quote_trap`,
  `rebinds_after`), `effective`, `summary`, `last_pass` (`QuakeBindsBoot`). Read-only.
  **QBINDS apply [title]** makes every `<gamedir>\FLEETKEY.CFG` byte-identical to the
  compiled-in `q1`/`q2` body now (refused on a modern host); the startup pass (before the
  "already provisioned - idle" return) and every GAMESYNC title do the same, and a settled
  box writes 0. The agent never writes autoexec.cfg - the staged autoexec execs the file.
  `HKLM\Software\RetroAgent\QuakeBinds`: absent/1 enforce, 0 neutral body, 2 hands off.
- **FAVAPPLY [dir]** (agent 1.104.0) - put this box's STAGED game-server
  favourites back into the game's own config, and answer with the counts
  (`staged`, `considered`, `restored`, `settled`, `foreign`, `no_target`,
  `failed`) rather than `OK`. `dir` restricts it to the targets belonging to
  one folder, matched in either direction, because a launcher may sit a level
  below the install folder. The HOST discovers and ranks the servers (a
  Pentium III cannot query the masters) and stages what it rendered in
  `C:\RETRO_AGENT\FAVS\`; the agent **never merges** - it replaces a file
  whose fingerprint the host recorded and **leaves anything else alone**, so a
  config somebody edited is the host's problem to re-render, not a launcher's
  to overwrite. `retro_agent.exe -fav [dir]` is the same pass as a CLI mode,
  which is what every staged title's `FLEETRES.BAT` calls (through the
  host-staged `FAVS\FAVAPPLY.CMD`, never the agent directly - an agent that
  does not know `-fav` would start a FULL AGENT in the launcher's console).
  Why launch time and not process-start: an engine reads its config once at
  startup. `agent/shared/favapply.h`, `scripts/gameindex/README.md`.
- **IPXSETUP [status]** (agent 1.97.0) — the IPX/SPX protocol as JSON: `mechanism`
  (netcfg / win98se_template / none + `why`), `state` (active / pending_reboot / broken /
  not_installed / not_supported / ...), `winsock_ipx` (THE post-condition), `catalog_ipx`,
  `address`, `frame_type`, `reboot_required`, `attempts`, `job`, `last_pass`
  (`IpxSetupBoot`). Read-only, no COM. **IPXSETUP apply [force] [retry]** installs it:
  XP via INetCfg `MS_NWIPX` (live with no reboot - the agent NEVER reboots NT); Win98 SE
  via the registry template + `NWLINK.VXD`/`WSIPX.VXD` from
  `Files\Utility\Retro Automation\ipx\win98se` (`scripts/fleet/stage-ipx98-payload.py`), live
  after the box's next reboot (`IpxSetupReboot`=1 lets the agent do that one reboot); Win7:
  not supported - NWLink was removed in Vista. A startup pass does the same ~100 s after
  every start. `IpxSetup`=0 switches it off; `IpxSetup9xTemplateOk`=0 shuts only the
  Win98 writes. See "IPX/SPX is installed by the agent" below.

### Linux-Only
- **PKGINSTALL name** — install package (auto-detects apt/yum/pacman)
- **PKGLIST** — list installed packages
- **SVCINSTALL** — manage systemd services

## Taking Screenshots

Agent returns raw 24-bit BMP. Always convert to PNG:

```python
import os
from PIL import Image

data = await conn.command_binary('SCREENSHOT 0')
os.makedirs('/tmp/retro-screenshots', exist_ok=True)
with open('/tmp/retro-screenshots/screen.bmp', 'wb') as f:
    f.write(data)
img = Image.open('/tmp/retro-screenshots/screen.bmp')
img.save('/tmp/retro-screenshots/screen.png', optimize=True)
# Now read screen.png to view
```

Zoom into regions for detail: crop with Pillow and resize with `Image.NEAREST`.

### "The fullscreen surface is black" is a PER-TITLE fact, not a per-box one

`SCREENSHOT 0` photographs most fullscreen games on the XP fleet perfectly —
D3D, OpenGL, DirectDraw and DOSBox alike. The "GDI returns black" rule is a
**Windows 7** fact that was wrongly generalised. On 2026-08-31 that sentence
had been copied onto **six** rows of `.133`'s compat matrix and was **false on
five of them** (Deus Ex, Master of Orion II, Redneck Rampage, Jedi Knight,
Warcraft II — all now `verified` from real frames). Only Aliens vs Predator is
genuinely black there, extrema `(0,0)` across the frame. **Take the picture
before writing that a picture is impossible.**

### An 8-BPP title photographs with the RIGHT geometry and the WRONG colours

This is worse than a black frame, because it looks like evidence. On a
256-colour display `BitBlt` copies palette *indices* and `GetDIBits` needs the
right palette to turn them into RGB; agent **1.79.1+** realizes the live system
palette into the capture DC, which fixes an 8-bpp **desktop** (A/B proven on
`.133`). It does **not** fix a **DirectDraw exclusive-mode** game — StarCraft,
Jedi Knight and Warcraft II program the DAC without telling GDI, so their
frames stay confetti. For those titles the colours are a *capture* limit and
the geometry in the frame is real; say so rather than calling the render broken.

### SEE WHAT THE MONITOR GETS on the Voodoo 5 6000 - `vcrctl fbshot --clut` (REQUIRED for a colour or quality verdict)

**User directive, 2026-12-15: "make sure the test harness can see the video
output so you can diagnose this", so a picture-quality claim is checked by
LOOKING at the output, not inferred.** On `.124` (V5 6000 on our `vcr-kmd`)
the harness photographs the frame the card's video processor scans out, the
desktop or a fullscreen Glide game's overlay, the whole 4-chip SLI frame,
following flips. With `--clut` it puts every pixel through the colour table
(CLUT) the DAC really uses, so the PNG holds the colours the monitor gets:

    EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\fb_<label>.bmp --clut   (plain EXEC, during play)
    DOWNLOAD C:\vcr\fb_<label>.bmp  -> PNG with Pillow -> Read the PNG and LOOK at it
    EXEC C:\vcr\vcrctl.exe clut 0 16      (the table itself; bank 0 = entries 0-255)

- **It needs `Diag\ClutRead = 1` at boot** (set on `.124` since 2026-12-15;
  `vcrctl info` `flags` has `0x2000`). Without it the JSON says
  `"colours":"UNVERIFIED ..."`, and that is no verdict.
- **Read the JSON as well as the picture:** `tc_clut_applied` true;
  `tc_clut_kind` `identity`, `ramp` (a gamma curve, fine) or **`palette`
  (false colours: the fault below)**; `tc_clut_exact` is true only at 24/32 bpp
  through a point-sampled layer (16 bpp is approximate, but the kind is exact).
- **These CANNOT see a colour fault.** They all read the frame BEFORE the CLUT:
  an engine screenshot, ddglide's LFB grabs, the agent's `SCREENSHOT`, `fbshot`
  without `--clut`, and `fbshot --probe`. On 2026-12-05 Quake III's colours
  were called "fixed" from an engine shot and `--probe`; the user saw them
  garbled for ten more days. **Found with this tool on 12-15:** our h5 Glide's
  same-mode hack put Windows at 8 bpp under the game, and GDI wrote its
  gamma-scaled palette into the bank the overlay reads. The capture showed the
  user's bright-yellow garble; the fix showed the right picture
  (`voodoo-cleanroom/vcr-kmd/evidence/colours_1214/`).
- **Limits.**
  - It is refused while multi-chip AA is live (an LFB read froze the board).
  - A read during one of Glide's gamma loads (open, `vid_restart`, close) can
    misplace that write. Read during steady play.
  - A single dark row can be the read racing a flip.
  - A MOVING scene comes out in horizontal bands from different frames: the
    read spans many flips (`flips` in the JSON). Judge the colours and the
    detail within a band, or capture a still scene (a menu, a pause).
  - `vcrctl` talks through ExtEscape, and a Direct3D game holding the display
    lock (Max Payne) parks it in the kernel. Use `--probe` there: it is safe,
    but it reads no colour table.
  - It is `vcr-kmd` only. On the vintage H5 lane or AmigaMerlin, a colour
    verdict still needs the user's eyes.
- **Driven end to end** by `voodoo-cleanroom/vcr-kmd/evidence/colours_1214/hw/q3_clut_run.py`:
  it launches Quake III from its shortcut, reads the table and an fbshot during
  the menu, closes the game with WM_CLOSE and saves the ring. Copy it for
  another title. Method in the `voodoo3-driver-dev` skill.

## A STATIC IMPORT WIN9x LACKS KILLS THE EXE AT LOAD — resolve it dynamically (REQUIRED)

**The agent must import nothing Windows 9x cannot resolve. A single unresolved
static import makes the WHOLE PROCESS fail to load — before `main()`, with no
log file, no error dialog and nothing on the box to point at it.** There is no
lazy binding to save you.

Found 2026-08-30 on **.243** (`N5R5L9`, Win98SE, Pentium P54C): the box was
stranded on agent **1.30.0** while the fleet ran 1.78.0, and 1.78.0 would not
start there *at all*. Diffing the two binaries' PE import tables named seven
NT-only entry points that had crept in:

| import | why 9x cannot resolve it |
|---|---|
| `OpenSCManagerA` `OpenServiceA` `ControlService` `QueryServiceStatus` `CloseServiceHandle` `ChangeServiceConfigA` | **Windows 9x has no Service Control Manager** — its `advapi32.dll` exports none of that family (`retrowall.c`, stopping the Themes service) |
| `CM_Get_DevNode_Status` | `setupapi.dll` on NT, **`cfgmgr32.dll` on 9x** (`gamesync.c`) |

Fixed in **1.78.1**: all seven resolve through **`agent/src/ntdyn.c`** with
`GetProcAddress` and degrade gracefully — on 9x `ntdyn_scm_available()` is
false, and the caller logs *"no Service Control Manager on this Windows"* and
skips, rather than failing. `video.c`'s own duplicate loader was folded into it.

- **`service.c` keeps its own, larger dynamic table** (it also needs
  `CreateServiceA`, `StartServiceCtrlDispatcherA`, … for NT service mode). It
  has always been dynamic and was never part of this bug.
- **NOT banned:** the four `SetupDi*`, `AdjustTokenPrivileges`,
  `OpenProcessToken`, `LookupPrivilegeValueA` — 1.30.0 imports them too and runs
  fine on that box. Do not widen the ban list by resemblance.
- **The guard is a PE-import assertion on the BUILT binary**,
  `tests/python/test_agent_win9x_imports.py` — *a source grep would not have
  caught this*: `OpenSCManagerA(...)` is perfectly ordinary C, and it sat in
  files right beside modules that already resolved the same names dynamically.
  ONE direct call anywhere recreates the import.

**Why this test is now a safety mechanism and not a nicety:** `spawn_helper()`
used to pass `lpThreadId = NULL`, which NT accepts and **Win95/98 rejects with
error 87** — so on 9x the `autoupdate`, `retrowall`, `watchdog`, `dosstage` and
`sharelog` threads silently never started. That is the only reason .243 never
pulled the unloadable binary and bricked itself. With that fixed, a 9x box now
auto-updates like any other, so a future NT-only import would take it dark with
**no supervision at all** — the `RetroAgent` Run key fires only at logon, and
recovery needs someone physically at the machine.

## NEVER READ A FILE THROUGH `EXEC` ON WIN9x — USE `DOWNLOAD` (REQUIRED)

**Reading a file by capturing `type`'s output through `EXEC` killed the Win98
agent on `.243` on 2026-08-31 and cost the box a trip to the keyboard.** `EXEC`
buffers the child's *entire* stdout and returns it in one frame; a 204 KB
`agent.log` on a 127 MB single-threaded Win9x agent is enough to take the
process down, and the 120 s timeout then tore the connection down mid-capture
as well (which Win98 Winsock handles badly — see the RST crash note below).

- **Use `DOWNLOAD <path>`** to read a file. It streams as binary instead of
  buffering through the command path.
- For a **Win9x agent log** the prescribed route is
  `retro_agent.exe -l <path on the share>`.
- Treat `EXEC` output as **small by contract**, especially on 9x. If a command
  could emit more than a few KB, redirect it to a file and `DOWNLOAD` that.

> ### ⚠️ "REDUCE IT ON THE BOX WITH `find`/`findstr`" IS NOT A SAFE WORKAROUND
> This section used to recommend exactly that, and **following it killed `.243`
> a second time on 2026-08-31**, four minutes after a clean boot:
>
> ```
> EXEC command.com /c find "to copy; C:" C:\RETRO_AGENT\agent.log > C:\GS1.TXT
> ```
>
> `PING`, `HWPROFILE`, `GAMESYNC STATUS` and `DIRLIST` had all just answered on
> that same connection. The `find` never returned and the agent was gone — 139
> open, 9897 accepting, 9898/9899 refused. Two power-cycles in one day, both
> caused by trying to read that log.
>
> **The redirect sends the output to a file, so the pipe the agent captures gets
> NOTHING** — "large stdout" does not explain this one. Running `command.com`
> under `EXEC` to walk a ~300 KB file on a 165 MHz / 127 MB single-threaded
> agent is enough on its own. So on Win9x: **to read a file, use `DOWNLOAD`,
> full stop.** `find`, `findstr` and `more` are not safer, they are the same
> trap wearing a smaller number.
>
> **Corollary for any recovery work on a 9x box: prefer agent-INTERNAL
> commands.** `REGREAD`, `REGDELETE`, `UPLOAD`, `DOWNLOAD`, `FILECOPY`,
> `GAMESYNC`, `ICONARRANGE` and `RESTART` all run inside the agent and spawn no
> child process. On a machine whose recovery needs a person at the keyboard,
> that is the difference between finishing the job and losing the box for an
> hour.

### ⚠️ A SUCCESSFUL TCP CONNECT IS NOT LIVENESS

When that agent died the ports read:

| port | state | what it means |
|---|---|---|
| 139 | **OPEN** | the OS and networking are perfectly fine |
| 9898 / 9899 | refused | the agent's listeners are gone |
| **9897** | **accepts, then never answers** | the alt listener is still bound |

**So a reachability check that merely connects reports a dead agent as healthy.**
Probe with a protocol-level `PING`. This is the same shape recorded for
pre-1.20.0 shutdowns, and the fixed shutdown path does **not** help when the
process *dies* rather than exits.

> **⚠️ BUT THAT SIGNATURE IS ALSO A *STALLED* AGENT (measured 2026-09-28).** On
> `.243`, a `LAUNCH`ed `FILL.BAT` ran DOS programs for 74 minutes and the ports
> read exactly this - 9898 refused, 9897 accepting and never answering - while
> the agent was alive: `LAUNCH` started `command.com` with creation flags 0, so
> on Win9x the DOS child ran **inside the agent's own console, a DOS VM**, and the
> one thread that serves every client blocked in its next console write
> (`printf("Connection from")`) until the batch ended. It resumed by itself the
> second the batch finished. The 2026-08-31 `EXEC command.com /c find ...`
> "deaths" were very likely the same mechanism. **Agent 1.89.1** gives a 9x
> `LAUNCH` child its own console and removes every console write from the
> multiplex serving path (`agent_console_quiet()`). **1.90.1:** with its own
> console, Win98 refuses any `command.com /c` LAUNCH line over 127 characters
> (CreateProcess error 31 - every Quake II benchmark launch), so a 9x LAUNCH
> whose first token is an existing `.exe` now skips command.com
> (`agent/shared/launchline.h`). `EXEC` still runs its child
> in the agent's console and still blocks the serving thread for its whole
> timeout by design - keep 9x `EXEC` to short commands. Before calling a 9x agent
> dead, check whether it is merely busy: the agent log (or the share's
> `agent logs\<HOST>-agent.log` mirror) shows a gap, not a restart.
>
> **Agent 1.90.0 takes the console off every serving and logging thread**, on
> NT too: a line is only queued in a bounded ring (`agent/shared/conring.h`)
> and one idle-priority thread writes it with no lock held, so a console that
> stops accepting output (a QuickEdit selection, a hung conhost/csrss - ADMIN-PC
> went deaf for 35 h after a display TDR, 2026-09-26) stalls that thread alone
> and the dropped lines are counted. QuickEdit is cleared on NT, and the console
> now starts MINIMIZED (NT: the agent minimizes itself; Win9x: `START /m` in
> `AGENTRUN.BAT` and in RESTART's batch) so it no longer covers the icons or
> invites the click that closes it.

**Recovery on Win9x needs a person** — nothing supervises the agent there (the
`HKLM\...\Run\RetroAgent` value fires only at logon), exactly as with a bare
`QUIT`. The machine is otherwise healthy; a reboot or double-clicking the exe
restores it.

### Win9x restarts: three traps, found on `.243` on 2026-09-25 (agent 1.85.0 fixes two)

- **`ExitProcess` can hang on Win9x.** 1.84.2 logged `shutdown complete;
  exiting process` at `QUIT` and the process was still alive 120 s later (a DLL's
  PROCESS_DETACH blocked), so the rollback-guarded swap tool gave up and the box
  had no agent until someone restarted it. **1.85.0+ ends a 9x agent with
  `TerminateProcess` after the log is closed** — verified: the next hand-over
  left no old process behind.
- **`RESTART` never worked on Win9x before 1.85.0**: its batch said
  `start "" "<exe>"` (cmd.exe syntax; Win98's START.EXE takes the `""` as the
  program). Fixed.
- **After a restart, Win98 can REFUSE `:9898` for about four minutes while
  `:9897` works.** The new instance logs `Listening on TCP :9898+:9897`, yet
  connections to 9898 are refused until the stack drops the old instance's
  closed listener (measured ~3 min 50 s). **Talk to `:9897` in the meantime** —
  it is the same agent. `retro_chat_daemon` claims the box again once 9898
  answers. Seen only when the OLD instance left through the pre-1.85.0
  `ExitProcess` path: two hand-overs from a 1.85.0 instance (which ends with
  `TerminateProcess`) had `:9898` answering at once.
- **To swap in a build on a running 9x box without a person**, run it under a
  DIFFERENT filename (e.g. `C:\RETRO_AGENT\RA185.EXE`) from a small batch that
  pings for 5 s and `start`s it, `LAUNCH` that batch, then `QUIT` the old agent —
  a lingering old process cannot then hold the exe you need, and staging the
  same build as `retro_agent_new.exe` lets `AGENTRUN.BAT` install it properly at
  the next boot.

### Agent 1.85.3: three more Win9x traps that kept `.243` stranded (2026-09-26)

- **A 9x update is STAGED, not swapped (verified on `.243`).** A Win9x process
  can outlive `TerminateProcess` while one of its threads sits in a blocking
  ring-0 call, so the exe stays locked, every rename in the swap batch fails
  and the batch restarts the OLD build - it did so on every update. 1.85.3
  copies the new build to `retro_agent_new.exe`, writes `agent.ver`, logs
  `Win9x: staged version ...` and keeps running; `AGENTRUN.BAT` installs it at
  the next logon (`boot: staged build installed`, seen on `.243` at 1.85.0 ->
  1.85.3). **So on a 9x box a new version arrives at the next reboot, not
  immediately.** To force one: stage it by `UPLOAD` and reboot.
- **`AGENTRUN.BAT`'s version check never fired.** It used `fc` + `if not
  errorlevel 1`, and FC never sets ERRORLEVEL on DOS/Win9x, so every boot
  logged `already on the share's version`. It now `find`s FC's
  "no differences" line (FIND does set ERRORLEVEL on Win98).
- **Win9x `REBOOT`/`SHUTDOWN` go through the SHELL (1.85.4) - REBOOT
  VERIFIED on `.243`.** Every earlier REBOOT there logged `REBOOT: initiating`
  and left Windows up with the agent gone. The real blocker: the old path
  `TerminateProcess`ed `RETRO_CHAT.EXE`/`COMMAND.COM` first, and on Win98 a
  Win32 console app's console is a DOS VM (**`WINOA386.MOD`, parented to the
  app** - not `CONAGENT.EXE`, which never even appears in `PROCLIST` there);
  killing the app orphans that VM, and Win98 will not shut down while a DOS VM
  is running, FORCE or not. It then kept itself alive (`g_power_pending`) on a
  theory the working reboot contradicts. 1.85.4 starts `rundll32.exe
  shell32.dll,SHExitWindowsEx <flags>` (2 reboot, 4 force, 1 shutdown, 8
  power off), kills nothing, and lets Windows close the agent like any console
  app. Verified 2026-09-26 23:46: `REBOOT: initiating via "rundll32.exe
  shell32.dll,SHExitWindowsEx 6"`, then `boot: AGENTRUN.BAT starting` - Windows
  really restarted, which no earlier agent REBOOT on that box achieved.
  **It was NOT unattended:** the operator pressed F1 at POST both times (see
  the next point). SHUTDOWN uses the same route and is not yet exercised. (1.85.3 had only dropped `CONAGENT.EXE` from the kill
  list - harmless on that box, and not the fix.)
- **Every `.243` boot shows `301-Keyboard Error`** (PS/2 keyboard plugged in
  directly) and until 2026-09-27 WAITED for F1 - so no reboot of that box came
  back unattended, and a box that "never came back" there was most likely
  sitting at that prompt, not in ScanDisk. **Fixed with CMOS 2Dh bit 3**
  (Compaq "POST Error Handling: skip F1 message"; `cmosw9x postskip on`,
  `scripts/fleet/win9x/`): POST now prints the error and boots on. VERIFIED on a
  warm reboot (operator watching, no key pressed: 301 shown, POST continued,
  agent back in 88 s). A power-on boot is not yet proven. Hard halts are not
  covered by any CMOS bit: 303 (keyboard controller), 102, a non-bootable
  diskette in A:, 162 (bad checksum - it still waits). Revert: `cmosw9x
  postskip off`.
- **Agent 1.86.0 re-asserts that bit at every start** (`agent/src/postskip.c`,
  decision in `agent/shared/postskip.h`), because the battery is dead and a
  power loss can take the setting away. It acts ONLY on Win9x and ONLY on this
  ROM (`COMPAQ` at F000:FFEA, `04/25/97` at F000:FFF5, `Compaq Deskpro 2000`
  in F000 - a ROMPaq changes the date and switches it off until someone
  re-proves the bit), waits for `clockfix` (the other RTC writer - it skips
  loudly rather than run beside it), trusts a bank read only when two in a
  row agree (0Ah's self-toggling UIP bit masked), refuses a bank that is not
  populated (15h/16h must say 640 KB - an erased bank has a "valid" zero
  checksum) or whose checksum is already bad, and makes **ONE** write per run
  to whichever of 2Dh/2Eh/2Fh change. Anything unexpected ends the run:
  restored to the snapshot where that is provable, the registers it cannot
  account for named, **no retry** - two pre-release reviews showed a
  "repair" from a torn snapshot corrupting 0Bh and a retry re-reading a lost
  restore byte as the new truth. Every byte put on the port is logged, and
  another register is only ever touched to take one of those bytes back out.
  The port loop is Win32-free and runs under a simulated-RTC test.
  **Why it is needed, measured 2026-09-27:** the box was powered off for ten
  minutes to fit a USB card, and POST rebuilt the CMOS from Compaq defaults -
  2Dh=00 (skip-F1 off), 1Bh=44 (the 80 GB disk auto-typed) - with a VALID
  checksum (0434h), so the next boot waited at 301 for F1. A valid checksum
  after a power loss is what lets the agent put the bit straight back.
  `PostSkipBoot` reads `PENDING: ...` until this start's pass has finished,
  so the previous boot's answer is never taken for today's.
- **Agent 1.86.1 also clears a stale 0Eh bit 2 ("time invalid", POST 163).**
  A power loss makes POST's RTC check (F000:227C) fail and set it, and
  NOTHING in POST clears it again - so every later POST, warm or cold, said
  163, reset the clock to 1980 and the CMOS to defaults (2Dh=00) and waited for
  F1: five boots in a row on 2026-09-27, with 1.86.0 dutifully logging
  `set now; 2Dh 00 -> 08` at each. clockfix sets the time through Windows,
  which never touches 0Eh. The agent now clears bit 2 (only bit 2; 0Eh is not
  checksummed) once the RTC passes the ROM's own check and reads 2024 or
  later, i.e. after clockfix. **So after a power loss: one F1, and from the
  next agent start every reboot is unattended again.** So: while the power
  stays on, every reboot is unattended; after a power loss that spoils the
  checksum, one F1 press and the next agent start restores the bit. Result in
  `HKLM\Software\RetroAgent\PostSkipBoot`; `POSTSKIP` reports it, `POSTSKIP
  apply` sets it now; `PostSkip`=0 disables the startup pass.
- **`.243`'s RTC backup is dead**: the clock reads 1980-01-04 at every cold
  boot (CMOS 0Eh bit 2 set) and `clockfix` resets it from the NAS. A power
  loss may also stop POST at "163-Time & Date Not Set" waiting for F1 - not
  yet confirmed; warm reboots do not stop there.

### `.243`'s second disk: a 1997 Compaq BIOS and an 80 GB drive (2026-09-27)

**The Compaq Deskpro 2000 BIOS (586C, 04/25/97) translates a drive by doubling
heads while cylinders > 1024, so any drive reporting more than 8,191 cylinders
overflows to 256 heads** - every BIOS read above head 0 then fails, ESDI_506's
verify read fails (`ESDI BIOS read failure` in IOS.LOG) and the WHOLE
secondary IDE channel is torn down (Problem 10). What brought the ST380013A
online, and what to keep in mind - full detail in
`scripts/fleet/win9x/README.md`:

- **2026-09-29: ALL 80 GB, natively under Windows (the user's choice).** The
  HPA is gone (`idewrite9x hpa 5JVQM4FT 156301487` = the native max), CMOS
  **1Bh = 00** so POST never types the drive, and Windows' ESDI_506 drives it
  natively (`ESDI\GENERIC_IDE__DISK_TYPE00_`): **D:** = partition 1 (4.2 GB,
  the DOS games, untouched) + **E:** = partition 2 (72 GB FAT32, 32 KB
  clusters - 16 KB would pass Win98's 16 MB FAT limit - type **0Bh** with
  1023/254/63 CHS placeholders, so a real-mode boot that finds a BIOS-typed
  drive fails its reads cleanly). Built on the host with `mkfs.fat` and
  written with `idewrite9x` in a boot where the channel was disabled; every
  sector read back. **The price: MS-DOS mode and the boot menu no longer see
  D:/E:** - DOS games there run from Windows. **After a power loss** the dead
  battery resets 1Bh to auto (44h), POST types the drive with the broken
  translation and **IO.SYS HANGS AT A BLINKING CURSOR** probing BIOS unit
  81h - measured 2026-09-29: drive removed boots, drive fitted after a
  power-off hangs, so agent 1.92.0's `CmosIde2Type` restore (which needs
  Windows up) never got to run. **Fixed below the OS by `cmosmbr`**
  (`scripts/fleet/win9x/cmosmbr/`): a 440-byte stage in the boot disk's MBR
  code area that, on this ROM only, sets 1Bh=00 and 2Dh bit 3 with the
  checksum, reads them back and warm-resets once (a warm POST does not
  auto-type), then chains the original Win98 MBR saved at **LBA 32** (LBA
  1-2 hold an OLD DOS MBR with a stale table - left alone). Installed and
  proven on `.243` 2026-09-29: 1Bh set to 44 by `cmosw9x restore`, one
  reboot, the agent found 00. So a power loss costs ONE F1 (POST forgets the
  skip bit before any code runs), then the box boots itself. Install/remove
  with `CMOSINST` in REAL DOS - on this box a guarded AUTOEXEC.BAT line runs
  `C:\CMOSMBR\ONCE.BAT` while `C:\CMOSMBR\ONCE.FLG` exists. **Not an
  MS-DOS-mode PIF: the agent's own console is a DOS VM, and Win98 will not
  exit to MS-DOS mode while it runs** (it asks to quit the agent; cancelling
  left ExitWindowsEx dead until a manual restart). Recovery if the disk ever
  will not boot: `CMOSINST REMOVE`, or `FDISK /MBR` from a Win98 boot disk.
  The agent's 1.92.0 pass stays as a second line. The logon share mapping moved
  from E: to **S:** (`MAPSHARE.BAT`). A new CMOS battery would make the
  reboot unnecessary. (History: the HPA had capped the drive at 8,191
  cylinders / 4.2 GB; ROMPaq SP15800 - not on the share - may fix the
  translation itself, which would give real DOS the disk back.)
- The volume is FAT32, 4 KB clusters, **partition type 0Bh** ending at
  cylinder 1021 - CHS FAT32, so a broken BIOS geometry makes DOS fail its read
  cleanly instead of entering the BIOS extended-read path that divides by the
  broken heads byte.
- **A warm POST does not auto-type a drive; only a power-on does.** With CMOS
  1Bh=00 a warm reboot leaves the BIOS without unit 81h and Windows' ESDI_506
  claims the disk natively (`ESDI\GENERIC_IDE__DISK_TYPE00_`). **With 1Bh=44
  and the HPA'd disk the BIOS STILL had no unit 81h** (2026-09-29: INT 13h
  AH=08 for 81h failed after a power-on), so the "a power-on gives real DOS
  the disk" hope was never true on this box.
- The SB16's IDE interface (`ISAPNP\CTL0024_DEV0001`) wants exactly
  170h-177h/376h/IRQ15; it is disabled so it can never take the channel.
- **NEVER run `ide9x`/`idewrite9x` once Windows owns the channel.** An
  `ide9x identify` there (2026-09-27) left ESDI waiting on a masked interrupt:
  every D: operation took ~30 s, the next reboot never completed and the box
  needed a person. The tools now refuse (exit 7) - keep it that way.
- **USB on `.243` (2026-09-27): an NEC uPD720101 card froze the box ~100 s
  after EVERY boot where Windows set it up** (Num Lock dead, no ARP; the BIOS
  never configures an add-in card here), EHCI or not - yet it ran 15 minutes
  when first detected at runtime. Once disabled at boot, Win98 will not start
  it later in a session (`CM_Enable_DevNode` -> `CR_INVALID_DEVNODE`). It was
  swapped for a **VIA VT83C572 (1106:3038) UHCI card, which works from boot**:
  controller + root hub problem 0, installed silently from the U98SEUSB stack
  (unofficial SP3.56 `SP3.CAB`; NUSB 3.3 lacks the USB 1.1 layer) with
  `MOUHID.VXD`/`KBDHID.VXD` staged so a USB mouse needs no CD. Recipe:
  fleetbook `win98se-usb-card-no-cd`.
- **A USB mouse (a composite wireless receiver) works on `.243` (2026-09-28)**
  after one controller restart: the port read connected-but-never-enabled with
  its change bit already consumed, which Win98's hub driver ignores; a
  `devctl9x` disable/enable of the VIA controller re-detected it. The procedure,
  the Setup source files to stage, and the one file to skip (`hidserv.exe`) are
  in `scripts/fleet/win9x/README.md`; `usb9x` reads the port state.
- **The hard freezes cost a registry rollback.** Win98 writes its registry
  lazily; the next Registry Checker found it damaged and restored the 05:18
  backup (`SYSBCKUP\rb003.cab`; the bad one is `RBBAD.CAB`). That silently
  re-disabled the PIIX3 secondary IDE channel (`IDEOFF` had been applied at
  05:16, `IDEON` at 05:21), leaving D: on MS-DOS compatibility mode - re-enabled
  with `devctl9x persiston` (`ConfigFlags=00`, takes effect next boot). **After
  any Registry Checker restore on this box, re-check `Enum\MF\CHILD0001`.**
  A file uploaded seconds before a freeze read back as another file's old
  clusters - run ScanDisk on C: and D:.
- **The Sound Blaster 16 is an ISA card the user pulls and refits.** Its IDE
  port (`ISAPNP\CTL0024_DEV0001`) stays DISABLED (`ConfigFlags=01`) so it can
  never take the secondary channel's 170h/376h/IRQ15.
- The DOS fill: `scripts/dosgames/prep_fill.py` packs titles on the host into
  `Files\Games\DOSFILL` (44 staged, incl. GTA 3Dfx and Wreckin Crew 3Dfx
  with the V2 overlay); `scripts/dosgames/fill_243.py` expands them on the box
  into `D:\GAMES`. DOSGAME shows at most 96 installed games (`MAX_LOCAL`).

## Win98 Known Issues & Fixes

### SYSFIX Command

Built into the agent. Always run `SYSFIX apply` on any new Win98 machine.

- `SYSFIX check` — report issues (read-only)
- `SYSFIX apply` — fix all issues

### vcache (Critical)

Win98 with >512MB RAM and no `MaxFileCache` limit: disk cache exhausts VxD address space → "Windows Protection Error" on boot. Looks like a driver problem but it's a memory bug. `SYSFIX apply` adds `MaxFileCache=262144` to SYSTEM.INI.

### Ghost PCI Entries

Removed hardware leaves registry entries that block PnP. `PCISCAN` shows ghosts. Delete via `.reg` file upload + `EXEC regedit /s`.

### Registry .reg Files on Win98

Win98 has no `reg.exe`. Write `.reg` files and apply with `EXEC regedit /s`:

```python
# Delete a registry key
reg = b'REGEDIT4\r\n\r\n[-HKEY_LOCAL_MACHINE\\Path\\To\\Key]\r\n'
await conn.send_command('UPLOAD C:\\WINDOWS\\TEMP\\fix.reg', binary_payload=reg)
await conn.command_text('EXEC regedit /s C:\\WINDOWS\\TEMP\\fix.reg')
```

### A DOS game's window stays open after it quits — end the launcher with CLS

**Windows 9x closes a DOS box on exit only when its screen is empty** (or the
PIF's "Close on exit", byte 63h bit 4, is set). A game that prints on its way
out - Descent, Quake - leaves a "Finished - <game>" window per launch.
Measured on `.243` (2026-09-29) with three marker-proven PIFs. Every staged
Win9x DOS launcher therefore ends with `cls` after the game;
`scripts/dosgames/stage_win9x_dos.py` generates it, and
`scripts/fleet/win9x/mkpif9x` sets the PIF bit for a shortcut made outside
GAMESYNC. **To see a full-screen DOS game from the agent**, `UIKEY ALT+RETURN`
puts it in a window that `SCREENSHOT` captures - a full-screen one reads back
as noise. **Only for a VGA mode-13h game:** on an SVGA title it page-faulted
WINOLDAP in `VGAFULL.3GR` and stalled the single-threaded agent until a person
dismissed the dialog (2026-09-29). Never send it in an unattended sweep - judge
a DOS title alive from its window (a full-screen DOS box sits at (3000,3000),
iconic) and close it with the "Windows cannot shut down this program" Yes.

### Win98 RST Crash

Abrupt TCP disconnects crash Win98 Winsock, taking down the whole machine. Always close connections gracefully. Never stop a dashboard/proxy while Win98 agents are connected.

## Debugging & Direct Agent Access

Connect directly over TCP for raw protocol access:

```python
import asyncio
from client.retro_protocol import RetroConnection

async def run():
    c = RetroConnection('AGENT_IP', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    status, data = await c.send_command('COMMAND_HERE')
    print(data.decode('ascii', errors='replace'))
    await c.close()

asyncio.run(run())
```

### Finding Agents on the LAN

```python
async def scan_subnet():
    tasks = []
    for i in range(1, 255):
        tasks.append(try_host(f'10.0.0.{i}'))
    await asyncio.gather(*tasks)

async def try_host(ip):
    try:
        c = RetroConnection(ip, 9898)
        await c.connect('retro-agent-secret', timeout=2.0)
        status, data = await c.send_command('SYSINFO')
        print(f'{ip}: {data.decode("ascii", errors="replace")[:100]}')
        await c.close()
    except Exception:
        pass
```

## The 3dfx Control Panel deploys itself (agent 1.94.0)

**User directive, 2026-09-29: the 3dfx Control Panel must be on the desktop on
every box with an applicable 3dfx card, put there by the agent when it loads.**
`fxpanel_ensure()` (`agent/src/fxpanel.c`, decision
`agent/shared/fxpanel.h`) runs in the gamesync startup thread after the
modern-host guard: on Windows 2000/XP with a PRESENT Banshee/Voodoo3/4/5
(`121A:0003/0004/0005/0009`, driver installed - a Voodoo 1/2 is 3D-only and does
not qualify) it copies `3dfxctl.exe` + `fxpanel.ico` from
`\\192.168.1.122\files\Files\Utility\Retro Automation\3dfx\` into `C:\RETRO_AGENT`
when missing or different, then `gs_place_tool_shortcuts()` places and CLAIMS the
"3dfx Control Panel" desktop shortcut, so GAMESYNC's end sweep keeps it.
`HKLM\Software\RetroAgent\FxPanel`=0 switches it off; `FxPanelBoot` records
each start (`ok: 0 copied, 2 current` on a settled box). **So a new panel build
reaches the fleet by publishing it there** (`push_3dfxctl.py`, or
`sharewrite.py put`), not by touching boxes. Copying an application changes
no driver or setting, so this is outside the rule below. Verified on `.124`
(with the old icon): files removed, restart -> both copied, icon on the
desktop; second restart -> nothing copied, shortcut untouched.

**The icon is OUR OWN artwork, never 3dfx's logo (user decision 2027-01-02):
3dfx's logo is a trademark.** `scripts/3dfx/3dfxctl/make_icon.py` draws it from
code - a chip with a waveform on its die, green on black
(`fxpanel_preview.png`) - as 16/32/48 px BMP images at 8 and 24 bits, so XP
and Win9x both draw it. Until then the agent shipped `3dfxlogo.ico`, lifted
from AmigaMerlin 3.1's `Driver Setup.exe`; that source is gone from the repo.
The new picture has a NEW file name because XP caches icons by PATH: an old
shortcut naming `3dfxlogo.ico` is rewritten once, and the agent deletes the
retired `C:\RETRO_AGENT\3dfxlogo.ico` after `fxpanel.ico` is in place.
**Publish `fxpanel.ico` to the share BEFORE the agent release that wants it**,
or every box logs `FxPanelBoot` PARTIAL and keeps its old 3dfx-logo shortcut,
and a fresh box gets the exe's own icon - which, in every panel build up to
2.4.6, is still 3dfx's logo (`3dfxctl.rc` takes `3dfxctl.ico`, now our
picture, at the next panel build).
Tests: `python/test_3dfxctl_desktop_shortcut.py`, `native/test_fxpanel.c`.

## 3dfx DRIVERS ARE NEVER CHANGED AUTOMATICALLY (agent 1.87.0+) (REQUIRED)

**User directive, 2026-09-27: the agent keeps a box's drivers correct "except
for 3dfx since those drivers should not be touched unless explicitly asked by
the chat".** Until 1.87.0 nothing enforced that: the XP missing-driver pass had
no vendor filter, and the image's `C:\D` carries four 3dfx INFs (I001-I003
from DriverPacks, V001 AmigaMerlin) that the agent's own matcher picked for a
Voodoo - `I003\3dfxvs2k.inf` for a V5, `I002\voodoo2.inf` for a Voodoo 2.

- **One rule, `agent/shared/drvsafe.h`.** A device is 3dfx if its ids carry
  `VEN_121A` (bounded) or `3DFX` (the V3 TV-out child is `DISPLAY\3dfxV3TV`,
  no vendor id at all), if it sits BELOW a 3dfx device, if it is a PCI bridge
  with one below it (the V5 6000's HiNT bridge - vcr-kmd drives the board
  clock through its GPIO), or if its bound driver names 3dfx/Voodoo/
  AmigaMerlin/vcr-kmd. An INF is 3dfx if ANY of its text does - I001/I003/V001
  also register a global `OpenGLdrivers\3dfx` ICD. `GLIDE` alone is not a
  marker (Alps GlidePoint touchpads).
- **Every driver path obeys it**: the missing-driver install, the `C:\D` tree
  scan and keep/reclaim guard, PREFER.TXT, `DRVUPDATE`, and on Win9x the PCI
  rescue: no re-enumeration while a 3dfx card **on the bus** has no installed
  (or disabled) driver - a re-enumeration lets Windows install one. The rescue
  reads **PCI config space** for this, because a Voodoo Win98 never enumerated
  has no registry key at all (.243's Voodoo 2, 2026-09-24); an unreadable
  config space refuses. A ghost key of a removed card, or a card the operator
  disabled, does NOT block the Voodoo 2 rescue (that rescue is what keeps Glide
  from mapping the board over RAM).
- **The one way past it: `ALLOW3DFX`**, one device, an explicit INF -
  `DRVUPDATE <id> <inf> ALLOW3DFX` (`PCIRESCAN force ALLOW3DFX` on 9x). The
  chat brain gates that token like REBOOT (`confirm=true` only when the user
  asked for that 3dfx change). **There is deliberately no registry switch** - a
  persisted "allow" is exactly the automatic behaviour the user forbade, and a
  test pins its absence. Hand-driven 3dfx work (the voodoo* skills, vcr-kmd
  deploys) is explicit by definition and unaffected.

## Keeping every other driver current — DRIVERS STATUS / UPDATE (agent 1.88.0 / 1.89.0)

The rest of the same directive: *"update all of the drivers on the box"*.

- **`DRIVERS STATUS`** (and `DRIVERS PLAN`, which adds the ranked candidates)
  gives every device ONE state from `agent/shared/drvplan.h`, judged in this
  order: `excluded_3dfx`, `disabled` (22/29, 9x ConfigFlags bit 0 - the
  operator's choice), `missing` (a driver-fixable problem, an Unknown/Other
  class, or no driver WITH a problem - XP's `ROOT\LEGACY_*` devnodes run with
  no class key and are `ok`), `problem` (not a driver's fault), `generic` (a
  DISPLAY adapter on the VGA stub), `ok`. NT and Win9x (`drv9x.c` reads
  `HKEY_DYN_DATA\Config Manager\Enum`). Report-only.
- **`DRIVERS UPDATE [missing|generic|all] [dry] [retry]`** (**Windows XP
  only** - the store holds XP x86 drivers, and Windows 7 would accept an
  undecorated XP models section; refused on a modern host and on Win9x)
  installs for the `missing` devices, plus the `generic` display adapters when
  asked. Arguments are **whole words** - an unknown word (`status`,
  `ALLOW3DFX`, `install`) is refused, never read as `all` and never run as a
  real install. Candidates: `PREFER.TXT` first (it names the build; the
  ranking alone hands a GeForce2 the 270.61 MOBILE driver), then the local
  `C:\D` if a fresh image still has it, else the **share's store**
  (`Files\OS\XPSP3-FLEET\$OEM$\$1\D`) looked up through its **index**
  (`Files\OS\XPSP3-FLEET\DRVINDEX\<bucket>.TXT`). A real install copies only
  the chosen candidate's directory to `C:\RETRO_AGENT\DRVSTORE` (size **and**
  write time, every copy checked, free space checked first) and deletes it
  again afterwards; each candidate is payload-checked and **confirmed by
  Windows**, and its forced id must not reach any 3dfx device, before the same
  forced, non-interactive, 10-minute-watchdogged install the fresh-image pass
  uses. Two boots per device at most (`DriverFixes`); a manual `retry` may
  pass that cap. `dry` judges the INF **where it sits on the share** and
  changes nothing. Every device gets an outcome that says what happened -
  `index_unreachable`, `fetch_failed`, `hung`, `skipped_install_hung`,
  `same_as_earlier_device` are never reported as "no candidate".
- **A hung install is left alone**: newdev.dll stays loaded, prompts stay
  off, the install lock stays held and `DRVUPDATE` refuses until the agent
  restarts - unloading the DLL under the stuck thread kills the agent when the
  dialog is dismissed.
- **"Never display" means the device AND the INF**: a video card with no
  driver sits under Other devices with a class that is not `Display`, so the
  automatic pass also refuses any `PCI\CC_03xx` device and any
  `Class=Display` INF.
- **A startup pass** runs the `missing` tier on every NT start - never
  display, never 3dfx - after the fresh-image pass, leaving it any device that
  pass already judged this boot. (**Not** gated on "not fresh": nothing ever
  deletes `newimage.flag`, so every boot of a PXE-imaged box counts as fresh -
  `.110`, imaged weeks earlier, still does.) `HKLM\Software\RetroAgent\DriverUpdate`=0 switches it
  off; `DriverUpdateBoot` records what it did. **Verified 2026-09-28** in a
  throwaway overlay of the build VM with an extra e1000 (retail XP has no
  driver for it): the pass found `L025\e1000325.inf` through the index, copied
  that one directory, and installed Intel PRO/1000 MT 8.10.3.0 in 3 s, no UI,
  device at problem 0. Re-verified on a fresh overlay after the review fixes
  (the local copy gone afterwards, the dry run copying nothing). On `.110` it
  reports the Intel PCI modem as `no_candidate` - the store has nothing for
  `8086:1080`.
- **One driver install at a time**: the startup passes, `DRIVERS UPDATE` and
  `DRVUPDATE` share one guard; whoever finds it held says so and does nothing
  (the passes flip the signing policy and non-interactive mode around each
  install, so two at once would restore each other's saved state).
- A `LegacyDriver` devnode with a problem (XP's `ROOT\LEGACY_VGASAVE`,
  problem 24) is a stopped service: `problem`, never `missing`.
- **The index is built with the agent's own code**: `scripts/fleet/drvindex.c`
  compiles `drvmatch.h` (model lines only) and `drvsafe.h` (3dfx INFs listed
  as `#skip3dfx` and left out), and `python3 scripts/fleet/driverstore.py
  publish` buckets it (`drvstore.h`, the one function both sides call),
  publishes each file verified through `/mnt`, `MANIFEST.TXT` last. **Rebuild
  and publish it whenever the image's driver tree changes** (`check` says
  whether the share is current, and flags a bucket the build no longer makes;
  `publish` deletes those once the new set is whole). It lives OUTSIDE
  `$OEM$`, so imaging never copies it onto a box. Ids are indexed WHOLE,
  braces included - `{GUID}\NVNET_DEV0057` split at the brace would never
  match an nForce NIC.
- **An INF is judged 3dfx without the word VOODOO**: the Adaptec RAID INFs
  (`arcsas.inf`) name their codename "Voodoo" and were being skipped. Device
  and bound-driver checks still use it.

## The image can ship a driver and still not install it (XP driver ranking)

**On XP, `DriverSigningPolicy=Ignore` suppresses the signature DIALOG, not the
driver RANK.** An untrusted driver node is penalised **+0x8000**
(`#I087 Driver node not trusted, rank changed from 0x00002000 to 0x0000a000`),
so an unsigned INF in `C:\D` can never beat a trusted in-box match. The device
then sits on Windows' own driver at **problem code 0** — it reports itself as
perfect — and nothing anywhere flags it. Found on **.124** 2026-08-29: a
freshly imaged GeForce2 GTS on Microsoft's nv4 6.14.10.5673 at 800x600x16 with
ForceWare 71.89 unused on its own disk. Full narrative: `retro-3dfx/FINDINGS.md`.

Compounding it: **`winnt.sif` carries only the SHORT early driver path (LAN +
chipset)**. Everything else waits for `DevicePath`, which `cmdlines.txt` writes
at **T-12 — after GUI setup has installed the devices**. So graphics, sound,
monitor and mass-storage in `C:\D` are copied, indexed, and never consulted.

**The fix, and the rule going forward:** a driver we must have is declared in
`scripts/pxe/driver-prefs.txt` (`<inf> | <marker in the inf> | why`).
`stage-oem.sh` expands it against the built tree into
`$OEM$\$1\D\PREFER.TXT` (`<hardware id>\t<INF>`), and the agent
**force-installs** those at first logon with
`UpdateDriverForPlugAndPlayDevices`+`INSTALLFLAG_FORCE`, which ignores ranking.
Ad hoc, on a live box: **`DRVUPDATE <hardware-id> [inf-path]`**.

- **Never let a heuristic pick the INF.** Three directories in the image name
  `DEV_0150`; the first one found is `G003\nv4_go.inf` — ForceWare **270.61
  mobile**, a 2011 driver for a 2000 card. Match on the build (`DriverVer
  7.1.8.9` = 71.89).
- **`gs_reclaim_drivers()` must never run before the force-install** (agent
  **1.59.0**). It used to delete the 2.4 GB `C:\D` payload whenever no device
  carried a problem code, which left .124 with neither the right driver nor the
  means to fix itself. It now also refuses while a preference that applies to
  *this* machine is unsatisfied — preferences for absent hardware never block,
  or the list would refill the 6 GB Gateway the reclaim exists for.
- Logic in `agent/shared/drvprefs.h`; tests `tests/native/test_driver_prefs.c`
  and `tests/test_pxe_drivers.py`.
- **A device XP leaves UNCONFIGURED does not need a preference** —
  `gs_install_missing_drivers()` handles those. This mechanism is only
  for devices Windows configures *badly* and therefore reports as fine.

### Until agent 1.85.1 that installer NEVER installed anything — and the reclaim deleted C:\D

Found 2026-09-25 while PXE-imaging a Dell Dimension 4600 (865G + ICH5). The
installer and the reclaim guard both searched `C:\D` for only a device's
**first** hardware id (`...&SUBSYS_xxxx&REV_02`), which no INF names. So on
every fresh image the display and audio were never installed, and the guard
concluded "nothing in `C:\D` serves it" and **deleted `C:\D`** from under
exactly the devices it served. `agent/shared/drvmatch.h` + `gamesync.c` now:

- match **model lines only**: DriverPacks INFs are full of ids in `;` comments,
  `ExcludeFromSelect`, `[*.PosDup]`, AddReg strings, and models sections XP x86
  never reads. A first fix that matched anywhere resolved ~600 ids to an INF
  that does not serve them. Families (`*PNP0501`, bare `USB\ROOT_HUB`,
  `PCI\CC_*`) are refused, because FORCE reaches every device sharing the id.
- rank the candidates, most specific id first. **Refuse any INF whose drivers
  were never staged**: 46 INFs list only `.sys` files that are absent, because
  they sit in a payload subdirectory `inject-drivers.sh` never copied. That
  covers every ATI display INF, Creative, USB 3.0 and FTDI. Files inside a staged
  `.cab` count as present. **Have Windows confirm** each candidate
  (`SetupDiBuildDriverInfoList` on the single INF) before forcing it.
- force with **`INSTALLFLAG_NONINTERACTIVE`** (0x4). XP SP3's `newdev` honours it,
  and it is the only thing that stops newdev's own finish-install wizard. Also
  set **`SetupSetNonInteractiveMode`** before every call, because newdev clears
  it; that covers setupapi's "Files Needed" prompt. Driver-signing policy is set
  to Ignore for the pass and then restored. DriverPacks edits INFs, which breaks
  their catalogs: the Dell 865G's `I015\ialmnt5.inf` is unsigned. Each install
  runs under a 10-minute watchdog.
- leave `PREFER.TXT` devices to the preference pass, try each device on at most
  two boots (`HKLM\Software\RetroAgent\DriverFixes`), and decide keep/reclaim
  with `drvmatch_keeps_tree()`. Test: `tests/native/test_drvmatch.c`.

**"Installed - device working" is not sound (agent 1.85.2).** On that same Dell
the SoundMAX driver installed cleanly and `waveOutGetNumDevs()` stayed **0**
across a reboot: `sysaudio.sys`, `kmixer.sys` and `wdmaud.sys` were not even on
disk. A WDM sound INF `Needs=WDMAUDIO.Registration`, which queues
`rundll32 streamci.dll,StreamingDeviceSetup …` entries in **HKLM RunOnce** to
register XP's kernel audio stack with the software-device enumerator; RunOnce
was empty and `Services\swenum\Devices` held none of them — consumed without
running (by what is unproven). Running the box's own `wdmaudio.inf` entries
installed eight `SW\{…}` devices and the wave device appeared with no reboot.
`gs_audio_stack_check()` now does exactly that on every NT start when a sound
card has a driver, there is no wave device and sysaudio is unregistered (two
attempts, `AudioStackFix`), and says `NO SOUND` when it cannot
(`agent/shared/audiofix.h`, `tests/native/test_audiofix.c`).

**Open image bug:** `scripts/pxe/inject-drivers.sh` copies only each INF
directory's top-level files (`find -maxdepth 1`), so payload subdirectories
(ATI's `B136646\`, Creative, Matrox) never reach `C:\D`. The agent now refuses
those INFs instead of prompting, but the drivers are still missing from the
image until the script copies subdirectories and the `$OEM$` tree is rebuilt.

## Remote Driver Installation

See the case studies in `docs/case-studies/` (index: [`docs/case-studies/README.md`](docs/case-studies/README.md)) for detailed real-world examples of:
- Ghost PCI device cleanup and driver installation (Voodoo3)
- vcache diagnosis and NVIDIA driver installation (GeForce2 GTS)
- A Win7 box that "crashes": display TDRs (0x117 live dumps in
  `LiveKernelReports\WATCHDOG`, not a BSOD) ended by the power button, and a wedged
  agent. The study separates what is proven from what is not
  ([`2026-09-win7-admin-pc-freezes.md`](docs/case-studies/2026-09-win7-admin-pc-freezes.md);
  fleetbook recipe `win7-box-crashes-check-for-a-tdr-before-calling-it-a-bsod`)

General pattern:
1. `SYSFIX apply` (always first on Win98)
2. Clean ghost PCI entries via `PCISCAN` + `.reg` file
3. Stage driver files: copy a vendor package from the SMB share (publish it there first - see the next section); `UPLOAD` is for our own builds
4. `LAUNCH` installer, walk GUI via screenshot-click loop
5. Post-install registry cleanup (broken Run keys, CPL extensions)
6. `REBOOT` and verify with `VIDEODIAG`

### Every driver you bring in goes on the share FIRST (REQUIRED, user directive 2026-12-15)

**Any driver package downloaded for a fleet box is published to the share
before it is installed, and installed FROM the share** - never left only in a
scratch dir, a box's `C:\Windows\Temp`, or a worktree. The next session (and
the next box with the same card) must find it there instead of re-hunting it.

* **Look first.** The share already holds two driver libraries: the older
  `Files\Drivers\<Vendor or board>\` (`Nvidia\`, `ATI\`, `3DFX\`, per-board
  packs such as `Asus P5QL EPU\`) and `Files\Utility\Drivers\` below. Search both,
  case-insensitively, before downloading anything.
* **Where a new package goes:** `\\192.168.1.122\files\Files\Utility\Drivers\<Vendor>-<version>-<os>-<arch>\`
  (`/mnt/retro-share/Files/Utility/Drivers/...` on the host),
  e.g. `NVIDIA-472.12-win7-x64\`, `AMD-22.6.1-win7-x64\`,
  `NVIDIA-270.61-winxp-x86\`. The vendor's installer keeps its original file
  name. Prerequisites shared by many drivers go in `_`-prefixed folders
  (`_win7-sha2\`, `_certs\`). Until 2027-01-01 this
  folder was at the share root (`Utility\Drivers\`); older notes and logs still
  name it there.
* **How:** `scripts/fleet/sharewrite.py put <file> "Files/Utility/Drivers/<folder>/<name>"`
  (md5 read back through `/mnt`). A headless session whose own `~/.azure` has no
  login can use `AZURE_CONFIG_DIR=/home/voidsstr/.azure` for the vault creds.
* **Record it:** name the share path in the fleetbook `log` entry for the box,
  and in the hardware recipe if the package is the answer for that card.
* **Read the signer** before publishing a Windows 7 x64 driver
  (`openssl pkcs7 -inform DER -in <cat> -print_certs`): the catalog and the
  `.sys` must be signed by **Microsoft Windows Hardware Compatibility
  Publisher** (-> Microsoft Root Certificate Authority 2010), or carry a vendor
  signature with a Microsoft cross-certificate. A package with neither
  (474.30: DigiCert Trusted Root G4 only) gets Code 52 - see fleetbook recipe 113.

### 3dfx Driver Installation (Voodoo 3/4/5) — Critical Notes

**DO NOT manually create Display class registry entries for 3dfx drivers.** Unlike NVIDIA, the 3dfx VxD (`3dfxvs.vxd`) requires full Win98 PnP context to initialize the hardware. Manually creating `Display\0000` entries results in VIDEODIAG showing `status: OK` but the display stays at 640x480 4-bit VGA — the VxD never actually initializes and the driver silently falls back.

**DO NOT add `device=3dfxvs.vxd` to `[386Enh]` in SYSTEM.INI.** It's a minivdd (miniport) loaded by `*vdd` during PnP, not a standalone VxD. Loading it via `device=` causes a Windows Protection Error.

**The Amigamerlin `Driver Install.exe` only copies files and INFs** — it does NOT create registry entries or configure PnP.

**What actually works:**
1. `SYSFIX apply`, clean ghost PCI entries from old cards
2. Copy Amigamerlin package to machine from SMB share
3. Run `Driver Install.exe` via `LAUNCH DRIVER~1.EXE` (use short name — spaces in filenames break LAUNCH on Win98)
4. Delete competing old INFs from `C:\WINDOWS\INF\OTHER\` (keep only the Amigamerlin `Voodoo.inf`)
5. Reboot → Win98 PnP detects card → prompts "Insert disk labeled 3dfx Voodoo driver installer disk"
6. Point the disk prompt to the `driver9x\` directory (e.g., `C:\WINDOWS\Desktop\am29win9x\driver9x`) which has `Voodoo.inf` and all driver files
7. Let PnP complete → reboot again → driver activates at correct resolution

**Amigamerlin 2.9 — the Win9x reference baseline.** Covers Banshee/Voodoo3/4/5;
INF section `Driver.InstallV3` for Voodoo3, `Driver.InstallV5` for Voodoo4/5.
**It is Win9x-only** (`am29win9x.exe`) — on Win2000/XP use **Amigamerlin 2.5 SE**,
which ships the `driver2K\` set.

Treat Amigamerlin as the **stable third-party yardstick to measure our two
in-house stacks against**, not as "the best driver": both source stacks (the
vintage H5 tree in `retro-3dfx` and the clean-room stack here) are under active
improvement, so any ranking goes stale. Note also that we have **never
benchmarked Amigamerlin as a complete stack** — every Amigamerlin row in the
benchmark DB is a *hybrid* running under our own ICD, so its own OpenGL path is
unmeasured and "Amigamerlin is slower/faster" is not a supported claim.
Comparison write-up: `retro-3dfx/DRIVER-STACK-ASSESSMENT.md` (commit `1768c53`).

## Known Machines

> ### The fleet is powered ON DEMAND — an empty sweep is NOT an outage
>
> The retro machines are **deliberately kept powered off**. They are switched on
> only when we are **making configuration changes to them** or when we are
> **gaming**. Most of the time a discovery sweep of `192.168.1.1-254:9898`
> correctly finds **zero agents**.
>
> - **Never report the fleet as down without first asking whether it is simply
>   off.** On 2026-08-18 eight agents answered; on 2026-08-23 none did, and
>   nothing had broken. (They also drop ICMP — `ping` fails on a box whose agent
>   is answering fine, so probe **TCP 9898**, never ping.)
> - **The chat daemon used to exit when discovery found no agents** — with
>   `Restart=always` that made a permanent rescan loop the steady state on a
>   host with the fleet powered down, and it made `daemon: NOT RUNNING` normal,
>   so the status check could not tell "fleet is off" from "the daemon is
>   broken". **Fixed 2026-08-28:** it now stays up with zero hosts and claims
>   machines as they boot (`rediscover()` already did the adding). It is safe
>   to leave enabled. If you see it exiting on an empty fleet again, that fix
>   has regressed — `tests/python/test_chat_daemon_conn_safety.py` guards it.
> - Judge host health by the **brain's heartbeat** and the daemon's *ability* to
>   claim — never by a live agent count.

Current fleet is on **192.168.1.0/24** (see "Per-box console accounts" above for
the full list).

> ### ⚠️ EVERY MEASURED FACT ABOUT A BOX LIVES IN [`docs/fleet-inventory.md`](docs/fleet-inventory.md) — NOT HERE
>
> **That file is generated, and this section deliberately holds no CPU, no
> card, no resolution, no free-space figure.** Each machine publishes its own
> hardware record to the share on every agent startup
> (`agent/src/hwpublish.c` → `…\Files\Utility\Retro Automation\fleet-inventory\<host>.json`),
> and `scripts/fleet/inventory.py` renders those records into that document:
>
> ```bash
> python3 scripts/fleet/inventory.py            # regenerate docs/fleet-inventory.md
> python3 scripts/fleet/inventory.py --check    # exit 1 if a box is stale or missing
> ```
>
> **The document is overwritten on every run, so it keeps no history.** For that,
> `python3 scripts/fleet/inventory.py --snapshot` also writes a dated folder to
> [`docs/fleet-inventory-history/`](docs/fleet-inventory-history/README.md) - every
> record as published, a `summary.json` and the rendered document. **Take one
> before and after every hardware swap** and commit it.
>
> **Why the table that used to be here is gone.** It was hand-maintained and it
> was wrong about most of the fleet. **Twice a box's graphics card was swapped
> without the docs noticing** — `.124`'s Voodoo 3 came out on 2026-08-11 and the
> stale claim survived for weeks, and `.133`'s Voodoo5 6000 is physically gone
> while three documents still named the box by it. Three machines carried a
> DX9-or-better GPU nothing mentioned, which would have wrongly refused
> 2004-era titles on five of eight boxes. A replacement table was *measured*
> on 2026-08-30 and was already drifting within the day.
>
> **Generating a document and keeping the hand-written one solves nothing** —
> it creates a second thing to go stale. So the generated file is the single
> source of truth for every measured field, and what stays here is only the
> prose a probe cannot discover: the traps below, and the per-box notes in
> `scripts/fleet/fleet-roster.txt`. **Do not re-add a specs table here.** If a
> figure is missing from the generated document, fix the probe
> (`agent/src/hwprofile.c`, `agent/src/hwextra.c`), not this file.
>
> **A stale or missing record is not an outage.** The fleet is powered on
> demand, so several boxes legitimately carry old data at any moment;
> `stale`, `never seen` and `unreadable` are three distinct states in that
> document and none of them is by itself a fault.

Per-box traps worth keeping — **prose only; the numbers are in the generated
file** and the roster line for each box repeats the one-liner:

- **The Voodoo 2 moved from `.171` to `.243` (Win98 SE, P166) — measured
  2026-09-24.** `.171`'s `Enum\PCI` has no `VEN_121A` key at all and a GeForce FX
  5500 drives its screen; `.243` has the card, driven by the 3.02.02 Glide kit, with
  a boot-time PCI re-enumeration (`PCIRESCAN`) because its BIOS leaves the card
  unconfigured. Its Glide shortcuts (Quake, Hexen II) are gated on the agent's
  `glide` capability, so they follow the card wherever it goes next.
- **A Voodoo 2 NEVER shows as a display adapter.** Its INF is `Class=MEDIA`,
  so `VIDEODIAG` and every display-class scan report only the Intel chip and the
  card looks absent. Detect it with `REGREAD HKLM SYSTEM\CurrentControlSet\Enum\PCI`
  → `VEN_121A&DEV_0002` (NB `VEN_1102&DEV_0002` is a Creative SB Live!, not a
  Voodoo). Two identical cards share ONE device key with separate instance
  subkeys, so descend a level to count them. **This box also answers slowly —
  use ≥8s TCP timeouts or sweeps miss it entirely.**
- **.124** had its Voodoo 3 removed 2026-08-11 and the whole 3dfx stack purged;
  it is on ForceWare 71.89. XP is on **D:**, Win98 on C:, and games live on both.
- **.145's `DISPLAYCFG get` reads the INACTIVE Intel HD**, not the discrete card
  driving the panel, so it reports a far smaller mode than the desktop really
  has. Cross-check against a `WINLIST` Program Manager rect before believing a
  suspiciously small mode on a dual-adapter box. (The generated inventory
  sidesteps this: it reports the **persisted** mode from the registry, which is
  also immune to a game exiting without restoring — `.123` and `.240` were both
  found sitting at 640x480 from a DOSBox leftover while driving 1080p panels.)
- **.133 sits just UNDER the 256 MB floor several 2004 titles publish.** That is
  not a rounding artifact — it is the number the capability gate sees. Read the
  exact figure from the generated inventory, not from memory.
- **.240 is the only disk-constrained machine still in service.** Check its free
  space in the generated inventory before staging anything large on it.

> #### ⚠️ THE VOODOO5 6000 IS NO LONGER IN `.133` (measured 2026-08-30)
>
> A draft of the table that used to live here said the V5 6000 was still a
> second adapter in `.133`. It is not, and that draft was written from the
> *previous* table rather than from a probe — which is the whole argument for
> generating this. Four independent reads all say the card is physically
> absent:
>
> - `VIDEODIAG` returns **one** adapter, the GeForce4 Ti 4600;
> - `HKLM\SYSTEM\CurrentControlSet\Enum\PCI` contains **no `VEN_121A` key at
>   all** — and a physically present card enumerates there even with no driver
>   bound, so this is the decisive one;
> - the Display class GUID has a single instance, `\0000`;
> - there is no `3dfx*` service and **no `glide*.dll` anywhere under `%SystemRoot%`**.
>
> **So the vintage Voodoo5 lane is down to ONE box, `.143`** — and even there the
> V5 5500 is the *second* adapter behind a GeForce 6800 that drives the panel.
> The `voodoo5-driver-dev` skill still names ".143 (V5 5500) and .133 (V5 6000,
> 4-chip)"; the `.133` half of that has no hardware behind it, exactly as the
> `voodoo3-driver-dev` skill lost `.124` when its Voodoo 3 came out on
> 2026-08-11. Do not size a Voodoo5 test matrix at two boxes.
>
> **Real Glide silicon on this fleet is now exactly two cards:** `.143`'s V5 5500
> (`121A:0009`, subsys `0002121A`) and `.243`'s Voodoo 2 (`121A:0002`; it was in
> `.171` until 2026-09 — the hardware moves, see the trap list above) — and
> this no longer has to be remembered: every box now reports its own
> `accelerators[]` from the PCI enumerator, so `docs/fleet-inventory.md` says
> which machines have 3dfx silicon and states positively where there is none.
> Every
> other box would run a Glide title through a wrapper or not at all — which is
> what makes the staged game-local `glide2x.dll` question a real one.

### A game-local nGlide in the LIBRARY hides a real Voodoo from every box that has one

**Game-local wins at load time.** Two staged titles ship a 1,310,720-byte nGlide
`glide2x.dll` beside their exe — `UnrealGold/System/` and `Carmageddon2/` — and
that wrapper shadows the real 3dfx `glide2x.dll` in `system32` (226,304 B on
`.171`, 258,048 B on `.143`). So on **exactly the two boxes that still have Glide
silicon**, the staged library guarantees the card is never used.

This has already been diagnosed once the expensive way, on `.171` (commit
`7823586`): UnrealGold was reported as *crashing*, had never crashed, and had in
fact spent the whole session on the software rasterizer at 100% CPU — the
wrapper's `grSstOpen` failed `(2, 3)` every time, so the game got neither the
card nor a working wrapper. **That fix was applied to the box, not to the
library**, so the next `GAMESYNC` restores the wrapper. Carmageddon2 carries the
identical wrapper and is still untested.

The staged `Unreal.ini` also still carries the values that stranded that session
(`WindowedRenderDevice=SoftDrv.SoftwareRenderDevice`, and a 1024x768x32 mode no
Voodoo 2 can scan out), so the library reproduces the bug on demand.

**The fix belongs in the per-box launcher, not in a staged constant** — this is
the same shape as the resolution problem: one staged tree, eight boxes, and any
single baked-in answer is wrong somewhere by construction. A box with real Glide
silicon wants the real `system32` Glide and `GlideDrv`; a box without wants
`D3DDrv` and may keep the wrapper. Deleting the staged wrapper outright is *not*
obviously right — it is the only Glide path the six non-3dfx boxes have.


Legacy rows below are from an older 10.0.0.0/24 network and are **not** current:

| IP | Hostname | OS | Hardware Notes |
|----|----------|----|----|
| 10.0.0.50 | Q0Q1G8 | Win98 4.10 | Voodoo5 5500 AGP, AWE64 PnP |
| 10.0.0.51 | VOIDSSTR-YOR7S5 | Win2K 5.0 | GeForce 2 GTS, SB Live |
| 10.0.0.52 | 2004-XP | Windows XP | 2047MB RAM |

## Windows activation / license status

To read a machine's Windows activation/license status (read-only, like
`slmgr /xpr`), use the agent's `LICSTATUS` command. It only *reports* status; it
does not modify activation state. Restoring activation on a licensed machine is
done through Microsoft's normal path (product-key entry / telephone activation)
by the operator — the offline confirmation-ID helper for that lives in the
private `retro-agent-private` repo, not here.

## SMB File Share

`smb://YOUR-SERVER/files/Files/Utility/Retro Automation/` — distribution point for agent binaries.

Upload: `curl --upload-file file -u YOUR-CREDS "smb://YOUR-SERVER/files/Files/Utility/Retro%20Automation/file"`

## Game/dedicated-server tooling

**The fleet's game servers now run on `whitebeast` (Windows 11; it answered at
**192.168.1.249** on 2026-09-24, not the .82 recorded earlier)**,
which has taken over from the old server box. Configs, the no-blood CS mod and
the host notes live here in [`scripts/game-servers/`](scripts/game-servers/).

Two hard-won rules from standing that up (full detail in
[`scripts/game-servers/README.md`](scripts/game-servers/README.md)):

- **Game servers run natively on Windows, never in WSL.** WSL2 here is in NAT
  mode, so a server bound inside WSL is unreachable from the 192.168.1.0/24
  fleet, and `netsh portproxy` cannot bridge it because portproxy is **TCP-only**
  while GoldSrc is UDP.
- **Never redirect `hlds.exe -console`'s stdout.** It needs a real console;
  `hlds.exe ... > log 2>&1` aborts it into a "Microsoft Visual C++ Runtime
  Library" dialog at `BreakpadMiniDumpSystemInit` and hangs it there — which
  looks exactly like a corrupt install and is a long detour to diagnose. The
  hung process also keeps its UDP port bound after exiting.

The older *Linux* dedicated-server installers and the `cs16-servers` ops skill
remain in the private **retro-agent-private** repo
(`.claude/skills/cs16-servers/`, `docs/game-compat-and-servers.md`).

## GAMESYNC sets the resolution too — GAMERES (agent v1.81.0+)

**The launcher half of the resolution fix (FLEETRES, below) cannot see the state
GAMESYNC itself writes.** `gs_run()` copies a title and then runs
`gs_merge_reg()`, which applies that title's staged `install.reg` — a
byte-identical constant shipped to every monitor on the fleet. `HalfLife1`'s
pins

    HKCU\Software\Valve\Half-Life\Settings   ScreenWidth / ScreenHeight

and there is **no `Software\Valve\CounterStrike` key at all** (read live on
`.240`), so that one value is the mode for *every* GoldSrc title on the machine.
Its own comment records that Counter-Strike **"ignores -w/-h on the command
line for the same reason"**. A launcher cannot undo something written after it
ran, so on a 1080p box the staged library re-pinned Counter-Strike at every
sync and nothing said so. Measured on `.191` (2026-09-04): 800x600, on a box
whose panel wants 1024x768.

So GAMESYNC now detects the monitor and writes each title's own configuration,
**after** `gs_merge_reg()`. That ordering IS the fix; anything that re-orders
those two calls silently restores the bug.

- **Decision:** `agent/shared/gameres.h` — Win32-free, so the regression test
  compiles the code the agent runs. It is a port of `fleetres.c`; keep them in
  step. `tests/native/test_gameres.c` + `tests/python/test_gameres_mirror.py`.
- **Probe and writers:** `agent/src/gameres.c` — EDID, the driver's full mode
  list, the persisted desktop mode, `ResCapW`/`ResCapH`, then INI / line /
  key=value / registry / cfg writers.
- **Command:** `GAMERES` reports the panel, **every mode the driver offers**,
  and the target, as JSON — the post-condition, not `OK`. `GAMERES APPLY [title]`
  runs the pass now. `GAMERES VERIFY [title]` checks every installed title
  (below).

### The pass runs on EVERY agent start (agent 1.98.0) — it did not before

**Until 1.98.0 `gameres` had exactly ONE caller, `gs_run()`, and on a
provisioned box the startup GAMESYNC thread returns before reaching it:**

    if (gs_file_exists(GS_MARKER)) { "already provisioned - idle"; return 0; }

That return is the NORMAL path on a fleet box. So **a machine whose MONITOR was
changed kept every game at the old panel's resolution, across any number of
reboots**, until somebody ran `GAMERES APPLY` or `GAMESYNC RESET` by hand —
which is exactly the failure this whole per-box mechanism exists to prevent,
and nothing reported it: the configs were internally consistent, the sync said
`state=done`, and the game simply asked for a mode the new monitor could not
show. Found on `.123` (2026-10-09), which now has a **CRT with no EDID at
1280x1024** and had Counter-Strike pinned at **1600x1200**. `.145` and `.197`
each carried the same one stale value — a rule added after their last sync,
which had therefore never reached them.

`gameres_startup()` (`agent/src/gameres.c`) now runs from the gamesync startup
thread **above** that marker return, beside `qbinds_startup()` — the placement
this file requires, because anything below it runs on almost no machine while
looking installed.

- **`HKLM\Software\RetroAgent\GameResBoot`** records each run; `GameRes`=0
  switches it off. Refused on a modern host, and it **refuses rather than
  falling back to `C:`** when `GamesDir` is unusable.
- **A SETTLED BOX READS `0 value(s) changed`.** The same non-zero count on
  consecutive boots means two writers are fighting over one file — the
  project's signature fault, and this line is what makes it visible.
- **`GAMERES APPLY` and the startup pass share ONE walker** (`gr_apply_all()`).
  Two copies disagree about which titles count as installed, after which
  "APPLY says 0 changed" and "the boot pass says 3" are both true.
- **`REGREAD` takes a KEY, not a value** — `REGREAD HKLM Software\RetroAgent\GameResBoot`
  errors and reads as "absent". Read the key and pick the value out, or you
  will report a present value as missing (it happened here with
  `QuakeBindsBoot`).
- **1080p is the RIGHT answer on the 1080p boxes.** `.145` and `.197` are
  EDID-confirmed 1080p LCDs; check the panel before treating 1920x1080 as the
  bug.

Verified on hardware (`.123`, 2026-10-09): broke the GoldSrc key back to
1600x1200 → `GAMERES VERIFY` `wrong=2` → one agent `RESTART` → `GameResBoot`
`2 value(s) changed … verify wrong=0` and the value read back 1280x960. Final
state 83 ok / 0 wrong / 0 absent across 53 titles. Test:
`tests/python/test_gameres_startup.py` (it fails when the call is moved below
the marker return — checked both ways).

### The id Tech 2 EXE is chosen per box too (agent 1.101.0)

Quake II, SiN and Soldier of Fortune have a FIXED mode table in the exe, and
the library's exes are patched so entry 9 is 1920x1080
(`provisioning/patches/idtech2`). On a 4:3 box that patch only takes away the
stock 1600x1200 - `.123`'s no-EDID CRT showed `[1920 1080]` in Quake II's
menu (2026-11-13). **GAMERES rule op `GR_OP_VARIANT`** now sets each exe to
`<Title>\fleetres-res\wide\<exe>` where the cfg rows hand `gl_mode 9`
(`gr_variant_want_wide(q2wide)` - ONE decision, so never stock+9) and to
`fleetres-res\stock\<exe>` everywhere else. The files the patch ADDS (SiN's
`menus\main.mnu` x3, SoF's `base\pak2.pak`) live ONLY under
`fleetres-res\wide\` in the library - shipped at their active names,
GAMESYNC would recopy each to every 4:3 box the agent removed it from, every
sync - and a 4:3 box deletes them only while they are byte-identical to ours.
The library's ACTIVE exes stay patched, so a box still on an older agent sees
no change. VERIFY reports `op: variant`, `expected`/`found` = wide|stock|absent.

### GAMERES VERIFY — is every installed title ACTUALLY at its resolution?

`APPLY`'s `values_changed` says the pass ran; it does not say a box is right,
and it never looked at the command-line titles at all. **`GAMERES VERIFY
[title]`** is read-only (registry opened `KEY_READ`, nothing written) and walks
**every directory in the games folder**, one JSON entry per title:

- `mechanism`: `config` (the title has `gr_rules`), `launcher` (no rules, but a
  `launch.txt` `.bat` or `Play*.bat` **calls** `FLEETRES.BAT` on a live line),
  or `none`. `launchers_with_fleetres` / `launchers_without` list them — a
  launcher that skips FLEETRES on a title with a mechanism is a finding
  (`summary.launcher_gaps`), though some are legitimate (software/DOS builds).
- `targets` (config titles): per rule `expected` (expanded for this box),
  `found` (on disk, trimmed; `null` = not set) and `ok` — `true`, `false`, or
  `"absent"`. **Defined by what APPLY would do:** `false` = APPLY would write it,
  `"absent"` = APPLY counts it in `targets_absent` (file not in this build, mod
  directory not installed). A cfg reports its setting lines as arrays and the
  first `missing` one.
- `target` + `kind`: what the title should get here — `wide` (the panel's own),
  `four_three`, `idtech2_q2wide` (gl_mode 9 → 1920x1080 on the patched exes),
  `turok2_list`, `dosbox:<desktop|original>` — read off the title's own rules,
  or for a launcher title off the `FR_*` variable its launcher passes, re-decided
  with the launcher's `-cap` exactly as FLEETRES.EXE does. **`engine_cap: true`
  + `cap_reason`** marks an answer below the panel's target that is the
  engine's limit (Turok 2 1024x768, a 4:3-only engine, a launcher `-cap`, the
  measured-incapable register `gr_incapable[]`) — not a failure.
- `summary`: `titles`, `ok`/`wrong`/`absent` (**config targets**),
  `launcher_only`, `unmanaged`, `config_titles`, `titles_wrong`,
  `launcher_gaps`; `box`: panel, `wide`, `four_three`, `idtech2_q2wide`,
  `turok2`, `cap`. ~27 KB for 55 titles (heap `json_t`).

**APPLY and VERIFY cannot disagree:** the writers decide "already right" with the
same functions VERIFY reports from (`gr_line_check`, `gr_cfg_check`,
`gr_reg_cmp` in `gameres.h`; `gr_ini_check`/`gr_reg_check` in `gameres.c`), so
after an APPLY with no failure `wrong` is 0. **Every GAMESYNC run verifies once
at the end** (not on an abort): a `GAMERES verify:` summary line plus one line
per wrong/absent target (first 40), and `GAMESYNC STATUS` carries
`gameres_verify_wrong` / `gameres_verify_absent` (`-1` = not verified yet). It
never fails the sync. **A settled box reads `gameres_verify_wrong: 0`.**

It found two things on its first read of the library (2026-09-29):
- **Turok 2's rules and launcher fought.** The rows used `%SEL43:WxH%` ("1" only
  when WxH *is* the 4:3 target); a 1080p box's 4:3 target is 1280x960, which is
  not on Turok's list, so GAMERES switched **every** mode off while the
  launcher switched 1024x768 on. The rows now use `%T2SEL:<w>%` — the
  launcher's own ladder (`gr_turok2_sel`: 640, 800, 1024 as `W43` reaches them).
- **A launcher `-cap` shrinks a 4:3 title below the cap on a 16:9 panel.**
  `Quake1`'s `-cap 1280 960` first caps the *widescreen* target to the largest
  16:9 mode inside it (1280x720 where the driver lists it) and the 4:3 ladder
  must then fit inside *that*: GLQuake gets **800x600** on the 1080p boxes, not
  the 1280x960 PER-TITLE-STATUS records. Same `gr_decide` in FLEETRES.EXE, so
  VERIFY reports what the launcher really does; the fix belongs in the cap
  logic of both (and a FLEETRES.EXE re-stage). `HexenII`'s launchers now carry
  `-cap 1024 768` (a 4:3 1024x768 on a 16:9 panel) against a measured 1080p.

**It covers PERSISTENT config only** — a file in the tree or a registry value.
A title whose mode is set purely on a command line (Quake 1's `GLQUAKE.EXE
-width`, Hexen II, Descent 3, Halo, Doom 3) is deliberately absent: there is
nothing on disk to write, and inventing a config the engine does not read is a
change that looks like a fix. Those stay with `FLEETRES.BAT`, which is why that
mechanism is not going away.

> **A SETTLED BOX MUST REPORT `0 value(s) changed`.** The pass logs what it
> CHANGED, for the same reason GAMESYNC logs `files_written`, and it earned that
> line immediately: the first hardware run reported 4 changes forever because
> `GR_OP_KV` was handed the bare value instead of `key=value`, so it replaced
> `ResolutionX=1024` with `1024` and then **appended** another `1024` every
> pass. Three runs left Descent 2's `DESCENT.CFG` with six junk lines and no
> resolution, and every run reported success. Verified after the fix on `.191`:
> **4 → 0 → 0**.

**The two writers of `fleetres.cfg` must not fight.** The launcher rewrites it
at every launch and this pass writes it at every sync, and their bytes will
never match — different banner comments, and SoF2's two launchers already write
two *different* bodies to the same `base\fleetres.cfg`. So `gr_w_cfg()` asks
"are the settings I need already present", line by line, comments excluded — not
"are the bytes equal". A byte comparison would report a change on every sync
forever and bury the one signal that detects a real fault.

**GAMESYNC and GAMERES must not undo each other (fixed in agent 1.93.2).** Until
then they did, on every box, on every sync: GAMERES rewrote `Thief2\cam.cfg`
(or a dosbox conf, or `DESCENT.CFG`) for the monitor, the next sync's resume
test saw "not the library's file" and copied the library's back, and GAMERES
changed it again - and install.reg's constants (CounterStrike16 pins the GoldSrc
key at 800x600) were re-merged and GAMERES put the box's values back. `.110`
wrote 11-22 files and reported 23 values changed on every quiet sync, rebuilding
the icons each time; `.243`'s "Descent1 - 2 value(s) set" every run was the same
fight. **The `.191` "4 → 0 → 0" above was measured with `GAMERES APPLY`, which
copies nothing - it cannot see this. Prove "settled" with two consecutive
SYNCS.** The fix is a per-box ledger `C:\RETRO_AGENT\GRLEDGER.TXT`
(`agent/shared/grledger.h`): for each file GAMERES rewrote, the library copy
before and GAMERES's file after; `gs_copy_file()` keeps the file while both
still hold, and copies as before when either changes (a library update, an edit
on the box). It can only turn a copy into a skip - a missing or damaged ledger
is the old behaviour. Registry values a GAMERES rule owns are captured before
`regedit` and put back after it. The `gameres:` line now ends `N adjusted
file(s) kept`; `GAMESYNC STATUS` carries `gameres_changed`/`gameres_kept`. **Verified on `.124` (2026-09-29):** 1.93.1 wrote 21 files and changed 36 values on a quiet sync; 1.93.2 wrote 18 once (the transition that fills the ledger), then 0 files / 0 values twice, "18 adjusted file(s) kept", icons left alone.

### The monitor's highest refresh rate, per resolution

**A refresh constant is the same defect as a resolution constant, one field to
the right** — a hardcoded 60 throws away 100 Hz on `.143`, 85 on `.133` and 75
on `.124`. So the pass asks the driver for **the highest rate this monitor
supports at each resolution**, which is not one number for the box: `.191`'s
Gateway VX1120 offers 100 Hz at 1024x768 and 75 at 1280x960.

Two ceilings bound it, and both are load-bearing:
* **the driver's own list FOR THAT RESOLUTION** — a rate it does not enumerate
  is a black screen on a CRT. The 0/1 Hz "driver default" entries are sentinels
  and are never chosen (the band is `refreshlogic.h`'s, measured on `.124`).
* **the EDID vertical-refresh maximum**, applied as each mode is *added* —
  only the best rate per resolution is kept, so clamping at read time would
  store a rate the panel cannot sync and leave nothing to fall back to. **With
  no EDID there is no measurement, so there is no clamp and no claim**: the
  answer is 0, which callers must read as *leave the refresh alone*, never 60.

**Most of the library has no refresh setting to write.** Quake II's and
GoldSrc's binaries carry no refresh cvar at all — only `timerefresh` and
`r_norefresh` — and Unreal Engine 1 keeps `RefreshRate` solely under
`[GlideDrv.GlideRenderDevice]`. Those engines take whatever the desktop is on,
**except UE1 on a Voodoo box, where GlideDrv IS the device** and its
`RefreshRate` is the vsync cap. The launchers (UT 436, Unreal Gold, Deus Ex)
have written it from `FR_HZ` at every start since 2026-10-02. Since agent 1.101.2,
GAMERES writes the same number (`%GLIDEHZ%`). Without it, anything that bypassed
the launchers read the staged 60Hz: the bench, the "3dfx Voodoo" shortcut and
the bare exe. A UT 436 bench on `.124` read 55.4 fps against 62.7 at 100Hz
(`evidence/perf_1205/ut99/refresh_ab` under vcr-kmd). A user playing from the
desktop icon was never capped. So the pass **raises the
persisted desktop refresh** to the panel's best at the mode it is already in —
upward only, resolution and depth untouched, EDID required, the result read
back rather than trusted, and `HKLM\Software\RetroAgent\RefreshMax = 0` to
switch it off. That is what reaches every title at once.

`seta r_displayRefresh` **is** written for id Tech 3 (confirmed present in
`quake3.exe`, `ioquake3.x86.exe`, `jasp.exe`, `sof2mp.exe` and `WolfSP.exe`),
and Serious Engine takes `gfx_iRefreshRate` - **the First Encounter's name; the
Second Encounter's Engine.dll declares `gap_iRefreshRate` instead** (until
2026-10-03 TSE logged "Identifier 'gfx_iRefreshRate' is not declared" at every
start and took the driver's default rate; its launchers now write both).

> **A file BOTH writers touch must get the SAME number from each.** The
> launcher rebuilds `fleetres.cfg` at every start and the agent rewrites it
> whenever one of its settings is missing, so a one-line disagreement means
> each rewrites the other's copy forever and the `0 value(s) changed` signal
> dies. Both therefore emit **`FR_HZ`, the persisted desktop rate** — not the
> per-target best — and the desktop raise above is what makes that number the
> highest the monitor supports. `stage-fleetres.py` and `gameres.h` are pinned
> together by `test_a_shared_cfg_is_written_identically_by_both_writers`.

**What cannot reach 1080p, and it is the engine, not this pass:** WON Half-Life
(4:3-only — handed 16:9 it falls to 400x300 and takes the desktop with it,
measured on `.240`), Quake 1's GLQuake (refuses above 1280x960, measured),
Turok 2, StarCraft, the Sith-engine Jedi Knights, and the pre-NewDark Dark
engine (System Shock 2, Thief Gold: `game_screen_size` up to 1024x768 - GAMERES
writes it since agent 1.101.3; until then it was wrongly registered 640x480-only
and both started at 640x480 everywhere). Those get the largest
correctly-proportioned mode they can reach.
**No longer on this list (2026-09-29, agent 1.95.0):** Quake II / SiN / Soldier
of Fortune run at 1920x1080 through a patched mode-table entry 9 (`FR_Q2WIDE`,
`provisioning/patches/idtech2`), and SoF2 / RTCW through `r_mode -1` (their fork
*does* have the branch; sof2mp's registered minimum was the blocker -
`provisioning/patches/idtech3-kin`). Measured on `.240`: every one of them
fullscreen 1920x1080, Quake II's Video menu reading `[1920 1080]`.
`GAMERES VERIFY` answers the same question per installed title on any box.
`provisioning/fleetres/PER-TITLE-STATUS.md` is the register,
per title, with the measurement behind each answer.

## One Staged Tree, Eight Monitors — the resolution is PER BOX (REQUIRED)

**A resolution written into a staged config is wrong somewhere by
construction.** The fleet is four 1920x1080 16:9 LCDs (`.123` `.145` `.240`
`.246`) and four CRTs — `.124` at 1024x768, `.143` with no readable EDID, and
**`.133` and `.171` are 4:3 TUBES** that were being driven at 1280x1024, i.e.
5:4 and visibly squashed. Until 2026-08-30 every title was pinned at 1024x768
and Tiberian Sun at 640x480.

So the fix lives **inside the staged tree and runs at launch**: each affected
title stages `FLEETRES.EXE` (54,784 B, mingw, pure Win32, **no SSE** so it is
safe on `.124`/`.133`/`.143`) plus `FLEETRES.BAT`, and its `Play <Game>.bat`
calls them before starting the game.

```bash
python3 scripts/fleet/stage-fleetres.py            # apply / re-apply, idempotent
python3 scripts/fleet/stage-fleetres.py --check    # is the share current?
```
Source and payload: `provisioning/fleetres/`. Tests:
`tests/python/test_fleetres_staging.py` plus new share-side checks in
`scripts/validate-staged-library.py`.

**Four findings this encodes — do not re-derive them:**

- **`wmic Win32_VideoController.CurrentHorizontalResolution` is WRONG.** It
  reported 640x480 on `.123` while the box was really at 1024x768. Use
  `EnumDisplaySettings`.
- **Never derive a target from the LIVE desktop mode.** A game that exits
  without restoring leaves the desktop at 640x480 — `.123` and `.240` were both
  found sitting there — so a launcher trusting it pins every LATER game to
  640x480 for good. Read the PERSISTED mode (`ENUM_REGISTRY_SETTINGS`).
- **DOSBox `fullresolution=original` changes the WHOLE DESKTOP** to the DOS
  mode (proved with `DISPLAYCFG` on `.145`). On a 16:9 LCD that is a stretched
  640x480 upscale left behind after a crash; `desktop` + `aspect=true`
  pillarboxes correctly. But `original` is right on a CRT — so neither value can
  be a staged constant, and the launcher writes it per box.
- **id Tech 3's `r_mode`/`r_customwidth`/`r_customheight`/`r_fullscreen` are
  `CVAR_LATCH`** — read once at renderer init. A staged `seta r_mode "6"` runs
  after `Com_StartupVariable` and before `R_Init` and therefore **beats the
  command line** (measured on `.123`). Those setas are now deleted from every
  staged `autoexec.cfg`, which ends with `exec fleetres.cfg` instead — a file
  the launcher writes fresh at every start. **Never put `seta r_mode` back**;
  the validator fails the library if you do. Note also that a per-user
  `%APPDATA%\Quake3\baseq3\autoexec.cfg` (retro-gameindex writes one)
  SHADOWS the staged file entirely, which is why the command line is kept as a
  second route. `+vid_restart` also fixes the latch and **exits ioquake3
  outright on `.246`** — not usable fleet-wide.

**Per-box ceiling** for hardware that cannot drive its own monitor:
`HKLM\Software\RetroAgent` `ResCapW`/`ResCapH` (REG_DWORD). Set to 800x600 on
`.171`, whose 3D is a **Voodoo 2** with a hard 800x600 limit hiding behind the
Intel 865G that every display-class scan reports instead.

**Per-box ceiling for ONE TITLE** (agent 1.105.0):
`HKLM\Software\RetroAgent\ResCap\<Title>` with REG_DWORD `W` and `H`, where
`<Title>` is the library/tree folder name. **Smallest of the three ceilings
wins** (launcher `-cap`, box `ResCap`, this one); both values must be present
and positive or it is ignored, never half-guessed. Read by FLEETRES.EXE for the
launcher titles and by GAMERES for the config ones through the one fold
`gr_title_cap()`, so `GAMERES VERIFY` reports it (`title_cap`) and cannot name
a target the launcher does not use. **Set on `.171`: `Doom3` = 800x600** - that
box's GeForce FX 5500 cannot play DOOM 3 at the panel's 1280x960, while Quake
III, CS 1.6 and UT99 are fine there, and a `-cap` in the staged tree would have
taken 2560x1440 away from `.252`. `provisioning/fleetres/README-FLEETRES.md`.

**`.171` no longer has the `ResCapW`/`ResCapH` above** - that was its Voodoo 2's
ceiling and the card moved to `.243` (the box reads `cap 0x0`). Do not re-add a
box-wide cap there to slow one title down.

**DOOM 3's Video menu reported a resolution the game was not rendering at**
(reported from `.171`, 2026-12-15, fixed in the same release). The launcher
passed a hardcoded `r_mode -1` - id Tech 4's working custom-mode branch - and
that menu is a choice widget bound to `r_mode` over the stock table, so it
displayed a table entry instead, and anything picked there was re-overridden by
the command line at the next start ("doesnt allow me to change"). It now passes
**`FR_D3MODE`**: the table index when the box's target IS an entry (800x600 is
4), `-1` otherwise. **id Tech 4's table is a THIRD table** - index 5 is
1024x768 where id Tech 2's is 960x720, index 7 is 1280x1024 where id Tech 3's
is 1152x864, and **1280x960 is not in it**, so the 4:3 tubes stay on -1 and
still misreport. Only an exact match gets an index: rounding to the nearest
would change the resolution to make the menu pretty.

### ⚠️ id Tech 4 IS THE OPPOSITE OF id Tech 3 HERE — the command line WINS

Everything above about stripping a latched `seta r_mode` is an **id Tech 3**
rule. **DOOM 3 (id Tech 4) re-applies `+set` startup variables a SECOND time,
after it has exec'd `DoomConfig.cfg`** — id's own source comments it
*"re-override anything from the config files with command line args"* — so the
launcher's command line beats the config and the title needs **no
`fleetres.cfg` at all**. Applying the idTech3 recipe there produces a launcher
that looks right and changes nothing.

Two more id Tech 4 specifics, both silent when wrong:
- the cvars are **camel-case**: `r_customWidth` / `r_customHeight`.
  idTech3's lower-case spelling is a *different name* and is ignored.
- **`r_aspectRatio` is a separate cvar** (0=4:3, 1=16:9, 2=16:10) and the engine
  derives horizontal FOV from it, so a 16:9 panel at the right pixel count with
  the default 0 is still stretched. `Doom3`'s launcher computes it per box from
  `%FR_W%`/`%FR_H%` by integer cross-multiply.
- **`DoomConfig.cfg` and `config.spec` must NOT be staged.** Both are per-box
  state the engine writes on exit; a copy captured on one machine carries that
  machine's resolution and detected machine-spec onto all eight.

## Copy protection: read the SafeDisc VERSION before you plan around it (REQUIRED)

**A staged title that says *"Cannot locate the CD-ROM/DVD-ROM"* is not
necessarily missing a CD key, and the disc image is usually not what is
short.** Doom 3 was tracked for a session as "one plain-text file away" when
retail 1.0 in fact raises that modal **before any key prompt**.

- **Identify it:** the PE has sections `stxt774` / `stxt371` and the string
  `BoG_ *90.0&!!  Yy>`.
- **Get the exact version, it is three dwords at `marker + 0x20`** —
  major/minor/subminor. **Locate the marker, do not use a fixed file offset.**
  An earlier version of this note said "file offset `0xfd4`", which was the
  address the version happened to land at in the two binaries first measured;
  it is not a constant and it reads garbage elsewhere. Verified 2026-08-31 on
  two more:

  | binary | `BoG_` marker at | `marker + 0x20` | fixed `0xfd4` |
  |---|---|---|---|
  | `Carmageddon2/Carma2_SW.exe` | `0x3d4` | **1.01.034** | `3246392461.3269002208...` (garbage) |
  | `BF1942/Mods/bf1942/Mod.dll` | `0xfd4` | **2.80.010** | garbage |

  Known values: `3 / 0x14 / 0x16` = **3.20.022** (Doom 3 retail),
  `2 / 0x50 / 0x0a` = **2.80.010** (C&C Generals *and* the BF1942 client),
  `1 / 0x01 / 0x22` = **1.01.034** (Carmageddon 2).

  **The version decides the whole plan**, which is why a wrong read is
  expensive: DAEMON Tools 3.47 emulates the **1.x** generation happily —
  Carmageddon 2 is not protection-blocked at all — and cannot satisfy **2.80**,
  which is what actually walls Generals and the BF1942 client.

- **The wrapper is not always in the .exe.** BF1942's SafeDisc lives in
  `Mods\bf1942\Mod.dll`; scanning only the executable reports the title clean.
- **Look for an OFFICIAL patch that drops the wrapper before reaching for a
  mounter.** id's Doom 3 1.3 does — its `Doom3.exe` has six ordinary sections
  including `.reloc`, no `stxt*`, no `BoG_`. Pull it without installing: run the
  InstallShield setup once and `7z x` `%TEMP%\_is2\<name>.msi`. EA's Generals
  ZH 1.04 does **not** — it is an RTPatch binary delta over `game.dat` and never
  touches the wrapper.
- **NEVER compare candidate exes by SIZE.** id's official 1.3 exe and the scene
  crack of it on the same share are **both 5,832,704 bytes**. Compare md5.
- **DAEMON Tools 3.47 does NOT satisfy SafeDisc
  2.80**, and the image is not the reason: the `.mdf` pairs here are
  2448-byte-sector dumps (2352 + 96 **subchannel**) with a real weak-sector
  table. Its emulation is set from the tray menu, and the four entries are
  **TOGGLES** — only *"All options ON"* is a SET — so verify the post-condition
  (checkmarks **and** a changed `d347bus\Cfg\khjeh` blob), never the click.
  It is **not** the fleet's only mounter — `.246` runs **WinCDEmu** (driver
  `BazisVirtualCDBus`), which `hwprofile` did not recognise until 2026-08-31.
  WinCDEmu does no copy-protection emulation at all, so it is *further* from
  satisfying SafeDisc, not closer: mounting is not the blocker, emulation is.

### THE VERSION IS ONLY HALF THE ANSWER — ASK THE IMAGE TOO (2026-09-01)

**A SafeDisc version DAEMON Tools can emulate does not mean this copy of the
disc can be satisfied. Emulation REPLAYS a protection the image must still
carry; it cannot invent one.** Everything above is about the *exe*, and it left
the other half unasked — which cost a full hardware pass on Comanche 4.

`C4setup\C4.EXE` from the FLT/IGG re-master is **SafeDisc 2.40.011** — squarely
in the generation 3.47 targets — and it is the *intact* retail binary, not a
crack (the retail `.text` is ciphertext; the `Crack\c4.exe` beside it, same
2,505,453 bytes, decrypts to ordinary `55 8b ec` x86). It renders on `.143`, and
then says *"Cannot locate the CD-ROM"* with the image mounted, with **all four**
emulation options on (verified by the checkmarks *and* the changed `khjeh`
blob), and with the disc's own `DRVMGT.DLL` / `00000001.TMP` copied into the
game directory the way a real install puts them.

The media is why. **SafeDisc 2 authenticates the disc by reading sectors that
MUST FAIL**, and in a 2352-byte raw dump those survive as sectors whose stored
EDC does not match their own bytes. Recomputing every sector's Mode-1 EDC:

| image | sectors | bad EDC |
|---|---|---|
| `SystemShock2/_disc/System Shock 2 (USA).bin` | 284,667 | **793** (673 runs, 819–10058) |
| `MaxPayne/_disc/MaxPayne.bin` | 357,635 | **600** (536 runs, 347779–357324) |
| `Comanche.4/FLT-COM4.BIN` | 358,557 | **0** |

The first two are SafeDisc titles that *work* here under DAEMON Tools — they are
the control, and without one "0 bad sectors" would be an observation rather than
a finding. The Comanche 4 image is a regenerated data rip with the protection
region stripped, which is exactly why that release shipped a Crack folder.

- **Ask both questions:** `python3 scripts/fleet/discprotect.py exe <binary>`
  and `… image <bin>`. Tests: `tests/python/test_disc_image_carries_protection.py`.
- **A `.iso` is a THIRD state, not "clean".** 2048-byte sectors have no EDC
  field, so the question is unanswerable from that format — never report it as
  zero. Blue Shift.iso is exactly 150,257 × 2048.
- **The same trap, one protection along:** retail Blue Shift's `bshift.exe` is
  **SecuROM** (sections `.cms_t`/`.cms_d`, entry point inside `.cms_t`, entropy
  7.17; Razor 1911's own `.nfo` for the title says `Protection: Securom`), which
  authenticates by **Data Position Measurement** — the angular position of
  sectors on a pressed CD. A plain ISO cannot carry that either, so DAEMON
  Tools' SecuROM emulation changed nothing there. Its "Wrong disc inserted."
  string is in **neither** the tree nor the disc, because it lives in the
  encrypted wrapper section: a string search coming back empty is evidence of a
  wrapper, not evidence there is no check.

### AND ASK WHO OWNS THE ENTRY POINT — six staged titles carry SafeDisc, three are protected (2026-09-01)

**A `BoG_` marker, an `stxt774`/`stxt371` section, a `.ICD` or the v1 runtime
DLLs are EVIDENCE OF SafeDisc, not evidence that SafeDisc still runs.** Half the
library's SafeDisc hits are litter left behind by an executable that was
replaced years before this project staged it, and treating them as protection
plans work around a wall that is not there.

The discriminator is the **entry point**:

| title | evidence | entry point | live? |
|---|---|---|---|
| MaxPayne | `BoG_` 2.51.020 + `stxt*` | **inside `stxt371`** | **yes** |
| BF1942 `Mod.dll` | `BoG_` 2.80.010 + `stxt*` | **inside `stxt371`** | **yes** |
| SystemShock2 | `SHOCK2.ICD` + v1 runtime | v1 **loader** (imports only kernel32/user32/advapi32/version) | **yes** |
| Carmageddon2 | `BoG_` 1.01.034, `.IIDKing` | `.text` | no — residue |
| RedAlert2 | `BoG_` 2.05.030, `stxt*`, `drvmgt.dll`, `secdrv.sys` | `.text` | no — residue |
| TiberianSun | `GAME.ICD` + full v1 runtime | `GAME.EXE` imports `ddraw`/`dsound`/`binkw32` | no — residue |
| UnrealTournament / …436 | `System\UnrealTournament.icd` | exe imports `core.dll`/`engine.dll` | no — residue |

Two traps, both hit before they were written down:

- **SafeDisc 1.x has NO `stxt*` section** — those arrived with 2.x. Carmageddon
  2 is 1.01.034 behind a plain `.text`/`.rdata`/`.data` table, so a
  section-only scan calls it clean. Search for the marker in every PE.
- **SafeDisc v1 hides nothing in the exe at all.** The shipped `.EXE` is a small
  loader and the game is the encrypted `<NAME>.ICD` beside it, so the loader has
  an ordinary MSVC entry point. Tiberian Sun is the control that stops "`.icd`
  present" being the rule: same `.ICD`, same v1 runtime, and `GAME.EXE` is the
  game.

`python3 scripts/fleet/win64-compat.py <library>` answers all of this per title;
`tests/python/test_win64_compat.py` pins it.

**On Windows 10/11 a live wrapper is terminal and DAEMON Tools is not the
answer** — Windows 10 never shipped `secdrv.sys` and Windows 11 additionally
hard-blocks these binaries in its own compatibility database. Mounting BF1942's
disc image on Windows 11 changed nothing. See `docs/win10-compatibility.md`.

### Cracked and repacked media MAY be staged (user decision 2026-12-15)

**The user holds original CD keys for the games on the share and withdrew the
old rule that a cracked copy cannot be staged** (that rule lived in
`scripts/game-servers/css/README.md`). A repack, a scene rip or a no-CD
executable that is ALREADY ON THE SHARE is acceptable staging source. The decision was
made about media already on the share; sourcing new cracks from the internet
was not discussed, so ask before doing that. Still
vault the user's real key (`fleet-gamekey-<title>`) and put it where the
engine reads it. Every technical rule above still applies: read which exe
owns the entry point, and record in `docs/staged-title-patches.md` which
binaries are not retail.

## Halo PC: ONE SIMULTANEOUS PLAYER PER CD KEY (measured 2026-08-31)

**Halo allows one concurrent player per key, and it reports the second machine
as `Your CD Key is invalid` — the same wording it uses for a key that is
genuinely bad.** That collision is the whole trap: the error was read as "this
key is wrong", the fleet's key was replaced, and the problem moved instead of
going away.

The experiment that settled it, one server (`.246:2302`), one key:

| | |
|---|---|
| `.145` joins alone | **in-game** |
| `.240` joins while `.145` is still connected | **"Your CD Key is invalid"** |
| `.145` disconnected, `.240` joins alone | **in-game** |

Same key, same box, same server. The only variable was whether another machine
was already using that key.

**THE MESSAGE EXISTS — IT IS IN `ui.map`, NOT IN ANY BINARY (corrected
2026-12-19).** This section used to say Halo has no "key already in use"
string at all, because "every binary in the tree was searched". Halo keeps its
UI text in the `ui.map` unicode string tags, and
`strings -el maps/ui.map` has **"Your CD Key is in use by another player."**
sitting one entry after "Your CD Key is invalid." — in the retail tree and the
Custom Edition one alike. So the two cases ARE distinguishable, and the server
chose the generic wording anyway: read the exact words on screen before
deciding which fault you have, and search `maps/ui.map`, never the exes, for
any Halo message. The original inference — "the game has no such message,
therefore no such check" — was wrong twice over.

**The neighbouring strings are the rest of the join-failure vocabulary**, and
one of them is the fleet's commonest Halo fault:
**"Connection rejected: Your client is newer than the server."** means a
**retail Halo** client was pointed at a **Halo Custom Edition** server — the
two speak different network protocol versions, and retail's is the newer one,
even though both binaries report 1.0.10.621. Both of this host's Halo servers
(`:2302` co-op, `:2304` MP) are Custom Edition, so the desktop's "Halo Combat
Evolved" icon has nothing on this LAN to join; "Halo Custom Edition" and
"Halo CE Co-op" are the ones that work. Measured on `.186`, 2026-12-19.

**So N machines in one Halo game need N DISTINCT keys.**

**SEVEN working keys are vaulted** as `fleet-gamekey-halo-pc` and
`fleet-gamekey-halo-pc-3` … `-8`, each tagged with the date it authenticated
and a `concurrency` tag stating the one-player limit. Every one was proved by
joining the `.246:2302` LAN server **as the sole player**, with all other Halo
instances killed and the session given time to expire first — a key that
"works" while sharing a session proves nothing. Screenshots are the evidence.

**`fleet-gamekey-halo-pc-2` is tagged REJECTED and kept deliberately**, per the
vault's `verified=` convention: it is refused by the server even as the only
player (tested twice, on two boxes), and keeping it stops someone re-trying it.
It installs and reaches the main menu exactly like the working keys — the
difference appears only at the server check, which is why "it launches" is not
evidence a Halo key is good.

**Format-check a key before deploying it.** Halo uses Microsoft's base-24
alphabet `BCDFGHJKMPQRTVWXY2346789`, which deliberately omits every look-alike
(`A E I L N O S U Z 0 1 5`). A 25-character key containing any of those cannot
be a Halo key and needs no hardware test — one supplied key was ruled out that
way in seconds.

Assign them with the box→key map (`scripts/halo/box-keys.txt`, keyed on
the hostname the box reports, vault NAMES only):

```bash
python3 scripts/halo/assign_keys.py --map --boxes 192.168.1.124,192.168.1.145
```

> **⚠️ GAMESYNC PUTS EVERY BOX BACK ON ONE KEY — the launcher undoes it
> (2026-09-28).** GAMESYNC merges a title's `install.reg` every time it walks
> the title, and Halo's carries the library key (`fleet-gamekey-halo-pc`):
> `.145` and `.240`, given distinct keys on 09-01, were measured back on the
> SAME key. So `assign_keys.py` also writes the box's key to
> `%ALLUSERSPROFILE%\RetroFleet\halo-key.reg` (outside the tree, so a purge
> keeps it), and the staged `Play Halo.bat` `reg import`s it at every launch
> (`stage-fleetres.py` `halo_boxkey()`). `audit_keys.py` reports the key a box
> PLAYS on and flags `registry only` - a box whose key the next sync reverts.
> Boxes still to assign when next powered on: `.145`, `.240`, `.123`, `.195`.

It builds each box's `DigitalProductID` with `make_dpid.py`, **reads the blob
back to verify**, never echoes a key (fingerprints only), and **refuses a
duplicate outright** — because a shared key produces the misleading error above
rather than an honest one.

**Audit what is actually on the fleet before believing the assignment held:**

```bash
python3 scripts/halo/audit_keys.py            # every roster box that answers
```

It reads each box's `DigitalProductID` back and prints a **fingerprint**, never
a key — two boxes with the same fingerprint carry the same key. It exists
because `assign_keys.py` only prevents a duplicate being *created*; a box that
was re-imaged, restored, or handed a staged `install.reg` carrying the library's
single key acquires one silently, and the symptom is a licensing error.

Two things it deliberately gets right, both of which are this project's
recurring failure shapes:
- **A switched-off box is `unreachable`, never "no key".** The fleet is powered
  on demand.
- **A shared key is only a FAULT between boxes that actually have `halo.exe`.**
  Measured 2026-09-01: `.133` and `.143` share one and neither has Halo
  installed (the gate refuses it there — no SSE2), so no game can be affected.
  That is leftover registry state from a fleet-wide `install.reg` push, and
  calling it a licensing fault would be a measurement artefact reported as a
  defect. It reports those separately and exits 0.

Fleet state at 2026-09-01: `.123`, `.145`, `.240` and `.246` have Halo installed
and **each carries a distinct key**, so all four can be in one game. `.124`,
`.171` and `.243` were switched off and are unaudited.

**Two useful facts for diagnosing this title:**
- **`halo.exe -connect <ip>:<port>` bypasses the menu**, which matters because
  Halo's shell ignores synthetic keyboard AND absolute clicks — the menu cannot
  be driven by the agent at all. `-connect` is how the LAN join above was
  tested with nobody at the keyboard. **It automates the CLIENT only.**
- **Retail `halo.exe` CANNOT be made a dedicated server — refuted on hardware
  2026-09-01, do not retry it.** The binary looks like it should: its strings
  hold `Dedicated server is running on map %s (%d / %d players)`, the whole
  `sv_map`/`sv_mapcycle_*` family, `init.txt`, and a bare `dedicated`.
  `-dedicated`, `-server`, `-console -dedicated` and `-console -exec init.txt`
  with `sv_map bloodgulch slayer` were each launched on `.145` and each landed
  on the **main menu** — unknown switches are ignored silently, with an empty
  log. `sv_map` is *server-only* and a client at the menu is not a server.
  Hosting needs `haloded.exe` (free official download, **not on the share**) or
  one person at the host's menu. Full write-up in
  [`docs/lan-multiplayer-status.md`](docs/lan-multiplayer-status.md).
- **A bound `UDP 0.0.0.0:2302` is NOT evidence Halo is hosting.** It is Halo's
  ordinary client port and is bound even when the game is sitting at the menu.
  That reading nearly passed as a working server.
- **Launch Halo through a `.bat` that `cd`s to the tree.** An absolute-path
  `LAUNCH C:\Games\Halo\halo.exe` does not set the working directory and dies
  on `Cannot find 'C:\config.txt'` before any other check runs — so that error
  says nothing about the key, the tree or the network.
- **A forced `taskkill` of `halo.exe` makes the next launch open a
  crash-recovery dialog** (*"the game did not exit correctly"*), which sits on
  top of everything and contaminated two runs here before it was noticed. Tick
  *"Don't show this warning again"* or expect to dismiss it every time.

**Key status (2026-08-31):** `fleet-gamekey-halo-pc` **works** — it
authenticates and plays. `fleet-gamekey-halo-pc-2` is **rejected even as the
only player**, tested twice on two boxes with every other instance killed and
the server given time to release the session; it may belong to a different Halo
release. Both install and reach the main menu identically — the difference only
appears when the server checks them.

## Keys and Secrets — Azure Key Vault `nsc-secrets-kv` (REQUIRED)

**Every product key, CD key, serial and credential this project depends on
lives in Azure Key Vault `nsc-secrets-kv`. The repo carries the *name* of a
secret and the command that fetches it — never the value.** Full working
detail, including the per-engine table of where each game keeps its key, is in
the **`fleet-keyvault` skill** (`.claude/skills/fleet-keyvault/SKILL.md`);
`scripts/pxe/SECRETS.md` remains the register for the PXE/XP-install secrets.

```bash
python3 scripts/fleet/keyvault.py list           # every fleet-* secret
python3 scripts/fleet/keyvault.py show <name>    # metadata + tags, NOT the value
python3 scripts/fleet/keyvault.py get <name>     # the value, on stdout
```

- **Naming:** `fleet-gamekey-<title>` for game keys, `fleet-winxp-*-key` for
  Windows product keys (named after the media they were verified against),
  `fleet-<service>-*` for host credentials. Currently vaulted game keys:
  `half-life-goty` (which every GoldSrc title on a box shares — HL, CS 1.6,
  Opposing Force, Blue Shift), `half-life-opposing-force`, `halo-pc`,
  `quake3-team-arena`, `sof2`, `ut2004`. **A vaulted key is not a staged
  title**: `fleet-gamekey-halo-pc` is `verified=pending` because the key has
  never validated, and Halo is **not** staged.
- **Every secret carries a `verified=` tag** recording *what proved it works* —
  `pending`, or a date plus the evidence, or `REJECTED by <media> on <date>`. A
  rejected key is **kept**, so nobody re-tries it (that is what
  `fleet-winxp-pro-sp3-product-key` is for). A key that merely exists is not a
  key that works.
- **Never pass a secret on the command line.** `keyvault.py set` takes `--file`
  or `--stdin` only; argv lands in shell history, in `ps`, and in transcripts.
- **`contentType` is capped at 255 chars** and Key Vault rejects a longer one
  with `Property  has invalid value`, naming no property. The helper checks first.

### Cloudflare — the credentials that reach beyond the LAN

**Cloudflare provides this dev host's connectivity from the internet**, so
unlike every game key here, a leak reaches past the isolated LAN. Vaulted
2026-08-31 from `~/Documents/cloudflare.odt` (token page project
`polished-bush-2355`): `fleet-cloudflare-account-id`,
`fleet-cloudflare-api-token` (**scope unverified — treat as account-wide**),
`fleet-cloudflare-r2-access-key-id`, `fleet-cloudflare-r2-secret-access-key`
and `fleet-cloudflare-r2-s3-endpoint`. The pre-existing
`fleet-cloudflared-tgz` and `file-cloudflared-cert-pem` are the tunnel client
and its origin cert — different things, not duplicates.

All were stored as `verified=pending`. **`fleet-cloudflare-api-token` was
checked on 2026-11-24:** it is an active ACCOUNT-owned token (verify it at
`/accounts/<account id>/tokens/verify`; `/user/tokens/verify` calls it
"Invalid API Token", which is misleading) that can see **no zones**, so it
cannot edit DNS for any domain. **For DNS use `fleet-cloudflare-dns-token`**
(added 2026-11-26): a USER token with Zone DNS Edit + Zone Read on the LAN
party site's zone only (`/user/tokens/verify` works for it), used by
`retro-agent-private/lanparty/scripts/cloudflare-dns.py`. Another zone means
widening it in the dashboard or minting a new one - the user creates tokens,
never an agent. **Never echo one into a transcript, a log, a commit, or the
dashboard.**

### ⚠️ `aisleprompt-kv` is a DIFFERENT vault and is not ours

There is a second vault, `aisleprompt-kv`, belonging to the AislePrompt
project, which the user has said is not to be changed. **Never read from it,
write to it, or reference it.** `keyvault.py` refuses it in code and
`tests/python/test_keyvault.py` asserts that it does. (`nsc-secrets-kv` also
holds some non-fleet entries — `file-aisleprompt-env`, `amazon-creators-*`.
Stay inside `fleet-*`.)

### THE VAULT IS THE SYSTEM OF RECORD, NOT A RUNTIME DEPENDENCY

**A staged `install.reg` carries the literal key, and that is correct.** A
Windows `.reg` has no syntax for indirection — `regedit /s` merges bytes — and a
retro PC must never need the internet to start a game. `GAMESYNC` copies a tree
byte-for-byte with no hook where a secret could be substituted, and adding one
would mean putting Azure credentials on the fleet, which is far worse than a CD
key sitting in a file on an isolated LAN.

So the vault answers *"what was that key?"* — after a NAS rebuild, when staging
a title on a second library, when a dialog needs it typed by hand. **Do not
"improve" a launcher, an `install.reg` or `GAMESYNC` into fetching a key at run
time.** The right shape is `scripts/pxe/make-xp-source.sh`, which pulls
`PRODUCT_KEY` from the vault **on the Linux host at image-build time** so what
reaches the fleet is a finished artifact.

### THREE categories, not two — the third is the one that breaks multiplayer

When you find a key-shaped value, classify it as one of **three** things. The
expensive mistake is folding the third into the first.

1. **A real per-copy secret** — a product key, a CD key, a credential.
   **Vault it**, tagged, and keep the literal in the staged tree.
2. **A deliberately-public fleet convention** — see below. **Document why**,
   rather than silently leaving it or pretending it is protected.
3. **Per-installation, machine-local state.** **Leave it alone, and say so.**
   It is not a secret; it is a value that must be *different* on every box, and
   centralising it — in `install.reg` or in a vault, identically — is what
   breaks LAN play.

`HKLM\SOFTWARE\Westwood\<game>\Serial` is category 3. It is generated **on
the box** by the launcher `.bat` from the system drive's volume serial. One
value handed to every box makes RA2/Yuri refuse the second machine with *"There
is already a player with your serial# in that game"*; **Tiberian Sun has the
same lineage and the same mechanism**, and a two-box LAN test on 2026-08-30
produced two different eleven-digit serials, exactly as intended. Vaulting
either would be actively wrong. The whole class is audited in
`Games-Library/_patches/PER-BOX-VALUES.txt`.

### Deliberately NOT secret — documented, not hidden

`retro-agent-secret` (the agent's shared secret, compiled in as the default and
assumed by ~20 scripts), `password` (the console account on every box, which XP
auto-login requires in cleartext), and the game servers' `retroadmin` /
`retro-vanilla` / `retro-noblood` rcon passwords are **fleet-wide conventions on
an isolated LAN with no WAN exposure**. Vaulting them would be theatre and would
break every script that assumes the default. Rotating the agent secret is a
fleet-wide operation — see the `security-posture` skill, not this one.
`SMB_CREDS = user:password` in `agent/Makefile` is a placeholder with `# EDIT:`
beside it.

### Never commit a literal

`tests/python/test_no_committed_secrets.py` greps every tracked text file for
key-shaped literals, for private-key/connection-string markers, and — the
catch-all — for the **actual values** of every `fleet-gamekey-*` secret pulled
live from the vault. It skips **loudly** when `az` is unavailable. **If you find
a secret in git history, report it and ask the user before rewriting history** —
many worktrees track this branch. (Swept 2026-08-30: history is clean.)
