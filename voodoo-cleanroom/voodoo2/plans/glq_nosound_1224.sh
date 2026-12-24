#!/bin/bash
# glq_nosound_1224 (Voodoo 2 lane, .243): GLQuake run under the conditions of its published figure.
#
# The target is [S2]'s P166: 60.5 fps, GLQuake demo1 at 640x480
# (voodoo-cleanroom/docs/research/v2-period-benchmarks.md, the GLQuake section).
# - [S2] ran with no sound and no CD audio.
# - [S4] and [S34] turn vsync off with FX_GLIDE_SWAPINTERVAL=0.
# Every GLQuake run on .243 so far had sound on and vsync ON. GLQuake never calls
# wglSwapIntervalEXT. Kingpin's MiniGL 1.48 (VOODOO\OPENGL32.DLL, 4cfb7da7) opens every context at
# swap interval 1, and wglSwapBuffers hands that interval to grBufferSwap (disassembly [I], not
# re-checked).
#
# What this plan runs, in every arm:
# - GLQuake demo1, with demo2 as a second check;
# - 640x480x16, with -nosound -nocdaudio;
# - the game started from C:\Q1B\RUN.BAT (glquake_win9x_bench.py --env), which SETs GLQ_PLAN_ARM to
#   the arm's letter - a name no Glide or MiniGL reads, so every arm starts the same way - and, in
#   every arm but n, FX_GLIDE_SWAPINTERVAL=0;
# - --poll 45: the runner's first read of qconsole.log comes 45 s after the launch, after demo1's
#   ~16 s timedemo and the load before it, so no agent contact lands inside the timed demo of a run
#   whose first poll found the result (results "polls" = 1; any other count is in the summary).
#
# The arms:
#   k  The tree as GAMESYNC left it: MiniGL 1.48 over 3dfx's 3.02.02 Glide 2 in C:\WINDOWS\SYSTEM
#      (KIT_MD5), FX_GLIDE_SWAPINTERVAL=0. A k arm must show no GLIDE2X.DLL beside GLQUAKE.EXE, the
#      kit in SYSTEM and nothing staged (results.json meta), or the batch stops.
#   n  The same as k with NO FX_GLIDE_SWAPINTERVAL: the swap waits for whatever the MiniGL asks.
#      k - n is the measured effect of the variable on this box - the only evidence the plan has
#      that the variable did anything, since GLQuake's log does not show it.
#   g  As k, with OUR Glide 2 staged as VOODOO\GLIDE2X.DLL (--stage). It is the build .243 runs
#      for Quake II: OURS_MD5, fork voodoo2-g3-iter e2706dd.
#      - stage_files reads the staged bytes back before any run;
#      - restore_files puts the box back in a finally, and reads that back too;
#      - a g arm whose put-back failed stops the batch AND KEEPS THE HOLD (below).
#      Windows 9x loads a DLL from the exe's own folder before the system folder's (MSDN,
#      LoadLibrary search order). On .243, q1shots.py proved it: our Glide staged there drew
#      (results/glq148_1221/shots).
# The order is w k n g g n k k g. w is an untimed warm-up staged like g, as glq148_1221's w was.
#
# Both Glides read FX_GLIDE_SWAPINTERVAL from the environment first:
# - 3dfx's kit (disassembly of 33688d39: grBufferSwap uses it in place of its argument);
# - ours (the fork's gpci.c and gglide.c).
# That a RUN.BAT's variables reach the game's Glide is shown on .243 by q1shots.py (the same LAUNCH
# line, FX_V2_SHOT). What the variable does to the swap is shown only by k - n.
#
# [S2]-comparability, checked after every arm (a mismatch stops the batch):
# - HWPROFILE: GenuineIntel family 5 at 150-180 MHz without MMX, ram_mb 1-64 (.243's cached box,
#   MaxPhysPage=4000) - the same rule as voodoo2/ue1run.py period_check;
# - both Glide registry keys read, and no FX_* or SSTV2_* value in them but the gamma ones (both
#   Glides read any such name there when the environment has none: sst1InitGetenv).
# What cannot be matched is printed in the summary's "Not matched with [S2]" block.
#
# Our Glide 2 is not tracked, so pass its path. It is archived at
#   ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_v2.dll
# Any other file is refused. This plan copies it nowhere: the runner uploads it to the box for the
# w and g arms only.
#
#   voodoo-cleanroom/voodoo2/plans/glq_nosound_1224.sh <our glide2x.dll>         prints the plan
#   voodoo-cleanroom/voodoo2/plans/glq_nosound_1224.sh <our glide2x.dll> --go    runs it
#
# The hold: the batch keeps retro-autodeploy and retro-gameindex off the box with a deployhold of
# its own (scripts/fleet/deployhold.py, by HOLDER).
# - It is refreshed before every arm.
# - It is released at the end, by that name only - UNLESS the batch stopped because the box needs a
#   person (no results.json, a staged file not put back, a dialog up, a game left running): then
#   the hold is extended to deployhold's maximum (KEEP_MIN) and kept, and a banner names the
#   clean-up. GAMESYNC never deletes, so a VOODOO\GLIDE2X.DLL left behind would put every later
#   GLQuake play on our Glide.
# - A live hold by anyone else, a hand-taken one included, is refused: nothing runs, and that hold
#   is left as it is.
# Results go to voodoo-cleanroom/voodoo2/results/glq_nosound_1224/<stamp>/: a log and results.json
# per arm, results.csv, and summary.md (each arm against 60.5, k - n, what is not matched).
set -u
HOST=192.168.1.243
OURS_MD5=cff8df2dc0681bf6608c34b6b32f42da   # our Glide 2, the build .243 runs for Quake II
KIT_MD5=33688d39d219b8531397665d5d57e455    # 3dfx 3.02.02 GLIDE2X.DLL, .243's SYSTEM copy (results/dither1222/box_final.json)
TARGET=60.5                                  # [S2] P166, GLQuake demo1 640x480
ARMS="w k n g g n k k g"
ARM_COUNT=$(echo $ARMS | wc -w)
HOLD_MIN=45                                  # one arm takes about 5 minutes; refreshed before each
KEEP_MIN=720                                 # deployhold.MAX_MINUTES: the hold kept when the box needs a person
HOLDER="voodoo2/plans/glq_nosound_1224.sh pid $$"
RENDERER='3Dfx Interactive Voodoo^2(tm)'     # MiniGL 1.48's GL_RENDERER - the 3.20 build says Voodoo(tm)

usage() { echo "usage: $0 <our glide2x.dll, md5 $OURS_MD5> [--go]" >&2; exit 2; }
[ $# -ge 1 ] && [ $# -le 2 ] || usage
[ $# -eq 1 ] || [ "$2" = --go ] || usage
DLL=$1
[ -f "$DLL" ] || { echo "!!! $DLL is not a file - nothing run" >&2; exit 1; }
GOT=$(md5sum < "$DLL" | cut -d' ' -f1)
[ "$GOT" = "$OURS_MD5" ] || { echo "!!! $DLL is $GOT, not our Glide 2 $OURS_MD5 - nothing run" >&2; exit 1; }
DLL=$(readlink -f "$DLL")              # before the cd: a relative path is the caller's
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
STAMP=$(date +%Y%m%d-%H%M%S)
R=voodoo-cleanroom/voodoo2/results/glq_nosound_1224/$STAMP

run_args() {   # the runner's arguments for one arm, one per line: $1 the arm, $2 its place
  printf '%s\n' --host "$HOST" --basedir 'E:\GAMES\Quake1' --exe 'VOODOO\GLQUAKE.EXE' --bpp 16 \
    --matrix 640x480:demo1,demo2 --runs 1 '--game-args=-nosound -nocdaudio' --poll 45 \
    --env "GLQ_PLAN_ARM=$1" --expect-renderer "$RENDERER" \
    --notes "glq_nosound_1224 $STAMP arm $2/$ARM_COUNT $1" --csv "$R/results.csv"
  [ "$1" = n ] || printf '%s\n' --env FX_GLIDE_SWAPINTERVAL=0
  case $1 in w|g) printf '%s\n' --stage "GLIDE2X.DLL=$DLL" ;; esac
}

echo "glq_nosound_1224: GLQuake on $HOST under [S2]'s conditions - the target is $TARGET fps"
echo "  our Glide 2: $DLL ($OURS_MD5)"
echo "  arms in order: $ARMS (w: a warm-up staged like g, not counted)"
echo "  k: nothing staged - MiniGL 1.48 over 3dfx's kit in C:\\WINDOWS\\SYSTEM ($KIT_MD5), FX_GLIDE_SWAPINTERVAL=0"
echo "  n: k without FX_GLIDE_SWAPINTERVAL - k - n is the variable's measured effect"
echo "  g: k with our Glide 2 staged as VOODOO\\GLIDE2X.DLL, put back after the arm"
echo "  hold: a deployhold on $HOST as \"$HOLDER\", $HOLD_MIN min, refreshed before each arm, released by that name"
echo "  results: $R"
i=0
for arm in $ARMS; do
  i=$((i + 1))
  mapfile -t args < <(run_args "$arm" "$i")
  printf '  %d %s: python3 scripts/benchmarks/glquake_win9x_bench.py' "$i" "$arm"; printf ' %q' "${args[@]}"; echo
done
[ "${2:-}" = --go ] || { echo "printed only - add --go to run it"; exit 0; }

deploy_hold() {   # hold | release [minutes]: the batch's own deployhold, by its own name only
  python3 - "$1" "$HOST" "$HOLDER" "${2:-$HOLD_MIN}" <<'EOF'
import sys
sys.path.insert(0, "scripts/fleet")
import deployhold
what, ip, by, minutes = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
if what == "hold":
    try:
        rec = deployhold.hold(ip, minutes, by, "GLQuake no-sound vsync-off A/B - voodoo2/plans/glq_nosound_1224.sh")
    except deployhold.HoldTaken as e:
        print("!!! %s - not this batch's hold: nothing more is run, and that hold is left as it is" % e)
        sys.exit(1)
    print("held %s until %s as %r" % (ip, rec["until_text"], by))
elif deployhold.release(ip, by=by):
    print("released this batch's hold on %s" % ip)
else:
    rec, why = deployhold.read(ip)
    print("no hold of this batch's to release on %s (%s)" % (ip, "held by %s" % rec["by"] if rec else why))
EOF
}

check_arm() {   # $1 the arm, $2 its place: is its results.json what this plan says it is?
                # exit 0 yes; 1 no - stop; 3 no, and the box needs a person - stop and KEEP the hold
  python3 - check "$1" "$R/arm${2}_$1.json" "$OURS_MD5" "$KIT_MD5" "$TARGET" <<'EOF'
import json, sys
arm, path, ours, kit, target = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], float(sys.argv[6])
ENV = {"GLQ_PLAN_ARM": arm}
if arm != "n":
    ENV["FX_GLIDE_SWAPINTERVAL"] = "0"
GAMMA = ("SSTV2_RGAMMA", "SSTV2_GGAMMA", "SSTV2_BGAMMA", "SSTV2_GAMMA")   # colour only: .243 sets 1.30
try:
    with open(path) as fh:
        j = json.load(fh)
except (OSError, ValueError) as e:
    print("!!! arm %s: no results.json (%s) - the runner stopped early, so the box state is unknown" % (arm, e))
    sys.exit(3)
meta, results, bad, person = j.get("meta") or {}, j.get("results") or [], [], []
if meta.get("env") != ENV:
    bad.append("the env recorded is %r, not %r" % (meta.get("env"), ENV))
g2 = meta.get("glide2x") or {}
md5 = lambda k: (g2.get(k) or {}).get("md5")
if md5("system") != kit:
    bad.append("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL is %s, not 3dfx's 3.02.02 kit %s" % (md5("system"), kit))
if md5("cwd") != "absent":
    bad.append("the batch's folder holds a GLIDE2X.DLL (%s)" % md5("cwd"))
staged = {k.upper(): (v or {}).get("md5") for k, v in (meta.get("staged") or {}).items()}
if arm in ("k", "n"):
    if md5("beside_exe") != "absent":
        bad.append("a GLIDE2X.DLL is beside GLQUAKE.EXE (%s): not the tree as GAMESYNC left it" % md5("beside_exe"))
    if staged:
        bad.append("files were staged in a %s arm: %r" % (arm, staged))
else:
    if [m for k, m in staged.items() if k.endswith("\\GLIDE2X.DLL")] != [ours] or len(staged) != 1:
        bad.append("our Glide 2 alone was not staged: %r" % staged)
    if md5("beside_exe") != ours:
        bad.append("GLIDE2X.DLL beside GLQUAKE.EXE read %s after staging, not %s" % (md5("beside_exe"), ours))
if staged or meta.get("game_local_after") is not None:
    after = meta.get("game_local_after") or {}
    if not after or not all((v or {}).get("ok") for v in after.values()):
        person.append("NOT PUT BACK: %r - the next k arm would not run on the kit, and GAMESYNC never "
                      "deletes" % after)
# [S2]'s setup, as voodoo2/ue1run.py period_check: a Pentium 166 without MMX, the cached 64 MB
hw = meta.get("hwprofile") or {}
cpu = hw.get("cpu") or {}
feats = [str(x).lower() for x in cpu.get("features") or []]
mhz, ram = cpu.get("mhz"), hw.get("ram_mb")
print("   %s HWPROFILE: %s family %s, %s MHz, features %s, ram_mb %s" % (
    arm, cpu.get("vendor"), cpu.get("family"), mhz, ",".join(feats) or "-", ram))
if cpu.get("vendor") != "GenuineIntel" or cpu.get("family") != 5 or "mmx" in feats \
        or not isinstance(mhz, (int, float)) or not 150 <= mhz <= 180:
    bad.append("HWPROFILE's CPU is %s family %s %s MHz%s - [S2] is a Pentium 166 without MMX" % (
        cpu.get("vendor"), cpu.get("family"), mhz, " with MMX" if "mmx" in feats else ""))
if not isinstance(ram, (int, float)) or not 0 < ram <= 64:
    bad.append("HWPROFILE's ram_mb is %s - not the cached 64 MB box (MaxPhysPage=4000)" % ram)
reg = meta.get("glide_registry")
if not isinstance(reg, dict) or not reg:
    bad.append("the Glide registry keys were not read")
for key, rec in (reg or {}).items():
    if isinstance(rec, str):
        if not rec.startswith("absent"):
            bad.append("HKLM\\%s %s: a Glide setting there would not be seen" % (key, rec))
        continue
    for name, data in rec.items():
        if name.upper().startswith(("FX_", "SSTV2_")) and name.upper() not in GAMMA:
            bad.append("HKLM\\%s sets %s=%s: both Glides read it when the environment has none - "
                       "not the driver defaults [S2] ran" % (key, name, data))
wins = meta.get("windows_after")
for x in wins or ():
    if x.get("class") == "#32770":
        person.append("a dialog is up after the arm: %r" % x.get("title"))
if not results:
    bad.append("no run came back")
for r in results:
    if r.get("left_running"):
        person.append("%s: %s" % (r.get("demo"), r.get("note")))
    if r.get("env") != ENV:
        bad.append("%s: the run's env is %r" % (r.get("demo"), r.get("env")))
    fps = r.get("fps")
    print("   %s %s: %s%s%s" % (arm, r.get("demo"),
                               ("%.1f fps" % fps + (", %+.1f%% against %.1f" % (100.0 * (fps - target) / target, target)
                                                    if r.get("demo") == "demo1" else "")) if fps else "no number",
                               "" if r.get("polls") == 1 else
                               "  (polls %s: a poll may have landed inside the timed demo)" % r.get("polls"),
                               ("  !!! " + r["error"]) if r.get("error") else ""))
if wins is None:
    print("   warning: WINLIST could not be read after the arm")
else:
    print("   windows up after the arm: %d DOS box(es), %d dialog(s) - meta.windows_after in %s"
          % (sum(1 for x in wins if x.get("class") == "tty"), sum(1 for x in wins if x.get("class") == "#32770"), path))
for b in bad + person:
    print("!!! arm %s: %s" % (arm, b))
sys.exit(3 if person else 1 if bad else 0)
EOF
}

summarize() {   # every arm that came back, against 60.5: $R/summary.md, and printed. $1 why the batch
                # stopped (empty: it did not), $2 the arm that failed its check (0: none)
  python3 - summary "$R" "$TARGET" "$ARMS" "$1" "$2" <<'EOF'
import json, os, sys
R, target, arms, stopped, bad = sys.argv[2], float(sys.argv[3]), sys.argv[4].split(), sys.argv[5], int(sys.argv[6])
GLIDE = {"w": "ours (warm-up)", "k": "3dfx 3.02.02 kit", "n": "3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL",
         "g": "ours cff8df2d"}
rows, cells, reg, hw, polled = [], {}, None, None, []
for i, arm in enumerate(arms, 1):
    p = os.path.join(R, "arm%d_%s.json" % (i, arm))
    if not os.path.exists(p):
        continue
    with open(p) as fh:
        j = json.load(fh)
    meta = j.get("meta") or {}
    if reg is None:
        reg = meta.get("glide_registry")
    if hw is None and meta.get("hwprofile"):
        hw = meta["hwprofile"]
    res = {r.get("demo"): r for r in j.get("results") or []}
    fps = {d: (res.get(d) or {}).get("fps") for d in ("demo1", "demo2")}
    err = "; ".join("%s: %s" % (d, res[d]["error"]) for d in sorted(res) if res[d].get("error"))
    if i == bad:
        err = "NOT COUNTED - it failed the plan's check" + ("; " + err if err else "")
    for d, v in fps.items():
        if v and arm != "w" and i != bad and not (res.get(d) or {}).get("error"):
            cells.setdefault((arm, d), []).append(v)
    polled += ["arm %d %s %s: %s" % (i, arm, d, r.get("polls")) for d, r in sorted(res.items()) if r.get("polls") != 1]
    rend = sorted({r.get("renderer") or "-" for r in res.values()})
    rows.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
        i, arm, GLIDE[arm], "%.1f" % fps["demo1"] if fps["demo1"] else "-",
        "%+.1f%%" % (100.0 * (fps["demo1"] - target) / target) if fps["demo1"] else "-",
        "%.1f" % fps["demo2"] if fps["demo2"] else "-", ", ".join(rend), err or ""))
md = ["# glq_nosound_1224 - GLQuake on .243, -nosound -nocdaudio, FX_GLIDE_SWAPINTERVAL=0 (n: not set)",
      "", "Target: [S2] P166, demo1 640x480, %.1f fps. demo2 has no published figure." % target, "",
      "| # | arm | Glide 2 | demo1 fps | demo1 vs %.1f | demo2 fps | GL_RENDERER | errors |" % target,
      "|---|---|---|---|---|---|---|---|"] + rows + [""]
mean = {}
for arm in ("k", "n", "g"):
    for d in ("demo1", "demo2"):
        v = cells.get((arm, d))
        if not v:
            md.append("- %s %s: no counted run" % (arm, d))
            continue
        m = mean[(arm, d)] = sum(v) / len(v)
        md.append("- %s (%s) %s: mean %.1f fps over %d (%s)%s%s" % (
            arm, GLIDE[arm], d, m, len(v), ", ".join("%.1f" % x for x in v),
            ", %+.1f%% against %.1f" % (100.0 * (m - target) / target, target) if d == "demo1" else "",
            "; above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - "
            "not recorded [I]" if m > 60.0 else ""))
md.append("")
for d in ("demo1", "demo2"):
    if ("k", d) in mean and ("n", d) in mean:
        md.append("- the variable's measured effect, k - n %s: %+.1f fps (k %.1f, n %.1f), both on 3dfx's kit"
                  % (d, mean[("k", d)] - mean[("n", d)], mean[("k", d)], mean[("n", d)]))
    else:
        md.append("- the variable's measured effect, k - n %s: not measured (no counted k or n run)" % d)
cpu = (hw or {}).get("cpu") or {}
md += ["", "## Not matched with [S2]", "",
       "- board and L2: [S2] DFI K6XV3+/66 (VIA MVP3); .243 a Compaq Deskpro 2000 (Intel 430HX), which "
       "caches the first 64 MB",
       "- RAM: [S2] 128 MB PC133; .243 ram_mb %s (HWPROFILE; Windows held there by MaxPhysPage=4000)"
       % (hw or {}).get("ram_mb", "not recorded"),
       "- CPU: [S2] Pentium 166; .243 %s family %s at %s MHz (HWPROFILE)"
       % (cpu.get("vendor"), cpu.get("family"), cpu.get("mhz")),
       "- MiniGL: [S2] not stated; here Kingpin's MiniGL 1.48 (4cfb7da7)",
       "- GLQuake: [S2] not stated; here 0.97 (the library's tree, research doc)",
       "- Voodoo 2 board and clock: [S2] STB 12 MB at 90 MHz; .243's board clock not recorded",
       "- command line: here also -condebug (the result is read from qconsole.log) and -bpp 16; "
       "[S2] did not state either",
       "- RETRO_CHAT.EXE left running (its polls park in the agent); earlier GLQuake baselines had it stopped",
       "- the refresh rate the swap was synced to (n arms): not recorded",
       "- agent polls inside a timed demo: %s" % ("; ".join(polled) if polled else
                                                 "none - every run's first poll (45 s) found its result")]
md += ["", "FX_GLIDE_SWAPINTERVAL=0 was SET by C:\\Q1B\\RUN.BAT in every k, g and w arm that passed the "
       "check (meta.env), and not in n. The game does not show it; k - n is what it did.",
       "Glide's registry keys on the box (every value; both Glides read FX_*/SSTV2_* names there when the "
       "environment has none): %s" % (json.dumps(reg) if reg is not None else "not recorded")]
if stopped:
    md += ["", "!!! STOPPED: %s" % stopped]
with open(os.path.join(R, "summary.md"), "w") as fh:
    fh.write("\n".join(md) + "\n")
print("\n".join(md))
EOF
}

mkdir -p "$R" || exit 1
deploy_hold hold || exit 1
trap 'deploy_hold release' EXIT
i=0
stopped=""
bad=0
person=0
for arm in $ARMS; do
  i=$((i + 1))
  deploy_hold hold > /dev/null || { stopped="before arm $i: the batch's hold could not be refreshed"; break; }
  mapfile -t args < <(run_args "$arm" "$i")
  log=$R/arm${i}_$arm.log
  echo "== $i $arm $(date +%H:%M:%S)"
  python3 scripts/benchmarks/glquake_win9x_bench.py "${args[@]}" > "$log" 2>&1 || echo "!!! arm $i $arm: the runner exited $?"
  rdir=$(grep -h '^results: ' "$log" | tail -1 | cut -d' ' -f2-)
  [ -n "$rdir" ] && [ -f "$rdir/results.json" ] && cp "$rdir/results.json" "$R/arm${i}_$arm.json"
  check_arm "$arm" "$i"
  rc=$?
  [ $rc -eq 0 ] && continue
  bad=$i
  stopped="after arm $i $arm: it is not what this plan says it is - see above"
  [ $rc -eq 3 ] && person=1 && stopped="$stopped; THE BOX NEEDS A PERSON - the hold is kept"
  break
done
summarize "$stopped" "$bad"
if [ $person -eq 1 ]; then
  # never hand a Win9x box with a faulted game, a dialog up or our Glide left beside GLQUAKE.EXE back to
  # retro-autodeploy / retro-gameindex: keep the hold at its maximum and say what has to be done
  trap - EXIT
  deploy_hold hold "$KEEP_MIN" || echo "!!! the hold could NOT be extended - retro-autodeploy may act on the box"
  cat <<BANNER
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
!!! $HOST NEEDS A PERSON: arm $bad stopped the batch (see above and $R/summary.md).
!!! - a game left running or a dialog up: close it at the box - never PROCKILL a faulted Win9x process;
!!! - E:\\GAMES\\Quake1\\VOODOO\\GLIDE2X.DLL must be ABSENT afterwards (the library ships none there,
!!!   and GAMESYNC never deletes): if it is there, remove it;
!!! - the hold is KEPT for $KEEP_MIN min as "$HOLDER". Release it, once the box is clean, with
!!!   python3 -c 'import sys; sys.path.insert(0, "scripts/fleet"); import deployhold; deployhold.release("$HOST", by="$HOLDER")'
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
BANNER
fi
echo "done $(date +%H:%M:%S)"
[ -z "$stopped" ]
