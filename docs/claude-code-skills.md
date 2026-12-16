# Claude Code skills

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what the code has since changed, with a link to where.*

## Claude Code Skills

The repo ships [Claude Code skills](../.claude/skills/) — packaged, battle-tested
operational workflows that Claude Code (or the Retro Chat brain) invokes by
name. Each `SKILL.md` encodes the tribal knowledge a task needs: preflight
checks, fleet gotchas, rollback paths, and the exact commands that work on
25-year-old Windows.

| Skill | What it does |
|---|---|
| [`driver-bench`](../.claude/skills/driver-bench/SKILL.md) | One-command 3dfx driver benchmark/optimize/track loop: preflight → stack detection (ALL-RETRO3DFX / HYBRID / RETAIL) → Q3 timedemo matrix → quality screenshot → results to JSON + production DB, keyed by driver version and exact stack composition. |
| [`deploy-3dfx-driver`](../.claude/skills/deploy-3dfx-driver/SKILL.md) | Deploy the self-built 3dfx XP driver package to a fleet Voodoo 3/4/5 box: HWID preflight, staged upload, backup, SetupAPI install (never raw-copy into `system32` — Windows File Protection reverts it), verify, rollback plan. Never reboots without explicit approval. |
| [`retro-benchmark`](../.claude/skills/retro-benchmark/SKILL.md) | Run the full automated retro GPU benchmark suite (Quake III, Unreal Tournament, Deus Ex, Serious Sam, Giants, 3DMark 99/2000/2001) on a fleet machine unattended and collect FPS/scores into a results folder + ASCII summary. |
| [`retro-wallpaper`](../.claude/skills/retro-wallpaper/SKILL.md) | Generate and deploy rotating "system dossier" wallpapers per machine — spec cards, games from the CPU- and GPU-release years, and a tech-milestone collage for the CPU year, cycled through 10 variants by an on-device rotator. |
| [`security-posture`](../.claude/skills/security-posture/SKILL.md) | Interactive, authorized security self-assessment and penetration test of the agent and the fleet — auth strength, network exposure, transport, update integrity, brain autonomy controls — with ranked hardening recommendations the user replies to and applies. Scoped to the user's own isolated LAN. |

> [!NOTE]
> **Since this was written:** a box with the fleet wallpaper - every machine
> imaged over the network gets it - shows that one, drawn for its screen's
> resolution by
> [`scripts/retro-wallpaper/gen_retro_wall.py`](../scripts/retro-wallpaper/gen_retro_wall.py);
> there the agent stops this skill's rotation and removes what would restart
> it. The rotation still runs on a box with no fleet wallpaper staged
> ([`agent/src/retrowall.c`](../agent/src/retrowall.c)).

Skills are how one-off fleet victories become repeatable: once a workflow has
been debugged against real hardware (which agent commands hang on Win98, which
launch pattern actually executes on a given box, which install step needs a
backup first), it gets written down as a skill so the next invocation starts
from the answer instead of the archaeology.

## The skills for fleet, driver and benchmark work (2026-12-16)

*Added 2026-12-16.* One line each; the `SKILL.md` in each folder is the skill.

| Skill | What it does |
|---|---|
| [`game-install`](../.claude/skills/game-install/SKILL.md) | install a game from the share onto a fleet PC, silently where the installer allows, by walking the GUI where it does not |
| [`gui-install`](../.claude/skills/gui-install/SKILL.md) | drive installer wizards on one box or many in parallel with `CLICKSHOT` / `SCREENDIFF` |
| [`install-utility`](../.claude/skills/install-utility/SKILL.md) | install a fleet utility (PowerStrip, Motherboard Monitor, 7-Zip, Daemon Tools) with the steps that stop it nagging at startup |
| [`install-iqlab`](../.claude/skills/install-iqlab/SKILL.md) | install or update the 3dfx Image Quality Lab on a box |
| [`player-profile`](../.claude/skills/player-profile/SKILL.md) | keep a player's per-game settings and key binds, capture them off a machine and push them onto another |
| [`retro-wallpaper`](../.claude/skills/retro-wallpaper/SKILL.md) | generate and deploy a box's "system dossier" wallpaper |
| [`driver-install`](../.claude/skills/driver-install/SKILL.md) | install a box's video driver end to end, including the per-game DLL sweep |
| [`gpu-driver-cleanup`](../.claude/skills/gpu-driver-cleanup/SKILL.md) | remove a previous card's drivers completely after a GPU swap |
| [`deploy-3dfx-driver`](../.claude/skills/deploy-3dfx-driver/SKILL.md) | deploy a self-built 3dfx XP driver package, with preflight, backup, verify and rollback |
| [`voodoo3-driver-dev`](../.claude/skills/voodoo3-driver-dev/SKILL.md) | build, test and deploy the clean-room stack (our MesaFX ICD and open Glide) |
| [`voodoo5-driver-dev`](../.claude/skills/voodoo5-driver-dev/SKILL.md) | build, test and deploy the vintage H5 stack on the Voodoo 5 boxes |
| [`driver-bench`](../.claude/skills/driver-bench/SKILL.md) | the 3dfx driver benchmark and A/B loop, every result keyed by driver version and stack |
| [`retro-benchmark`](../.claude/skills/retro-benchmark/SKILL.md) | the automated game and 3DMark benchmark suite on a fleet machine |
| [`fleet-ai-diagnose`](../.claude/skills/fleet-ai-diagnose/SKILL.md) | health-check the Fleet AI engine across the fleet |
| [`fleet-ai-monitor`](../.claude/skills/fleet-ai-monitor/SKILL.md) | open and read the live Fleet AI console |
| [`fleet-ai-train`](../.claude/skills/fleet-ai-train/SKILL.md) | run distributed training or inference across the fleet |
| [`security-posture`](../.claude/skills/security-posture/SKILL.md) | an authorized security self-assessment of the agent and the fleet, with ranked hardening steps |
