#!/bin/bash
# glq_nosound_1224 (Voodoo 2 lane, .243): GLQuake run under the conditions of its published figure.
#
# The target is [S2]'s P166: 60.5 fps, GLQuake demo1 at 640x480
# (voodoo-cleanroom/docs/research/v2-period-benchmarks.md, the GLQuake section).
# - [S2] ran with no sound and no CD audio.
# - [S4] and [S34] turn vsync off with FX_GLIDE_SWAPINTERVAL=0.
# Every GLQuake run on .243 so far had sound on and vsync ON. GLQuake never calls
# wglSwapIntervalEXT. Kingpin's MiniGL 1.48 (VOODOO\OPENGL32.DLL, 4cfb7da7) opens every context at
# swap interval 1, and wglSwapBuffers hands that interval to grBufferSwap (disassembly). So no run
# could pass the 60 Hz retrace that the MiniGL asks Glide for.
#
# What this plan runs, in every arm:
# - GLQuake demo1, with demo2 as a second check;
# - 640x480x16, with -nosound -nocdaudio;
# - FX_GLIDE_SWAPINTERVAL=0, through glquake_win9x_bench.py --env: the game starts from
#   C:\Q1B\RUN.BAT, which SETs the variable first.
#
# The two arms:
#   k  The tree as GAMESYNC left it: MiniGL 1.48 over 3dfx's 3.02.02 Glide 2 in C:\WINDOWS\SYSTEM
#      (KIT_MD5). A k arm must show no GLIDE2X.DLL beside GLQUAKE.EXE and the kit in SYSTEM
#      (results.json meta.glide2x), or the batch stops.
#   g  The same, with OUR Glide 2 staged as VOODOO\GLIDE2X.DLL (--stage). It is the build .243 runs
#      for Quake II: OURS_MD5, fork voodoo2-g3-iter e2706dd.
#      - stage_files reads the staged bytes back before any run;
#      - restore_files puts the box back in a finally, and reads that back too;
#      - a g arm whose put-back failed stops the batch, because the next k arm would then run on
#        our Glide.
#      Windows 9x loads a DLL from the exe's own folder before the system folder's (MSDN,
#      LoadLibrary search order). On .243, q1shots.py proved it: our Glide staged there drew
#      (results/glq148_1221/shots).
# The order is w k g g k k g. w is an untimed warm-up staged like g, as glq148_1221's w was. Of the
# counted arms, k comes first.
#
# Both Glides read FX_GLIDE_SWAPINTERVAL:
# - 3dfx's kit (disassembly of 33688d39: grBufferSwap uses it in place of its argument);
# - ours (the fork's gpci.c and gglide.c).
# GLQuake's console log names no Glide setting, so the variable is SET but not proven by the game.
# A mean above 60 fps would show that the swap did not wait [I].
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
# - It is released at the end, by that name only.
# - A live hold by anyone else, a hand-taken one included, is refused: nothing runs, and that hold
#   is left as it is.
# Results go to voodoo-cleanroom/voodoo2/results/glq_nosound_1224/<stamp>/: a log and results.json
# per arm, results.csv, and summary.md (each arm against 60.5).
set -u
HOST=192.168.1.243
OURS_MD5=cff8df2dc0681bf6608c34b6b32f42da   # our Glide 2, the build .243 runs for Quake II
KIT_MD5=33688d39d219b8531397665d5d57e455    # 3dfx 3.02.02 GLIDE2X.DLL, .243's SYSTEM copy (results/dither1222/box_final.json)
TARGET=60.5                                  # [S2] P166, GLQuake demo1 640x480
ARMS="w k g g k k g"
HOLD_MIN=45                                  # one arm takes about 5 minutes; refreshed before each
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
    --matrix 640x480:demo1,demo2 --runs 1 '--game-args=-nosound -nocdaudio' \
    --env FX_GLIDE_SWAPINTERVAL=0 --expect-renderer "$RENDERER" \
    --notes "glq_nosound_1224 $STAMP arm $2/7 $1" --csv "$R/results.csv"
  [ "$1" = k ] || printf '%s\n' --stage "GLIDE2X.DLL=$DLL"
}

echo "glq_nosound_1224: GLQuake on $HOST under [S2]'s conditions - the target is $TARGET fps"
echo "  our Glide 2: $DLL ($OURS_MD5)"
echo "  arms in order: $ARMS (w: a warm-up staged like g, not counted)"
echo "  k: nothing staged - MiniGL 1.48 over 3dfx's kit in C:\\WINDOWS\\SYSTEM ($KIT_MD5)"
echo "  g: our Glide 2 staged as VOODOO\\GLIDE2X.DLL, put back after the arm"
echo "  hold: a deployhold on $HOST as \"$HOLDER\", $HOLD_MIN min, refreshed before each arm, released by that name"
echo "  results: $R"
i=0
for arm in $ARMS; do
  i=$((i + 1))
  mapfile -t args < <(run_args "$arm" "$i")
  printf '  %d %s: python3 scripts/benchmarks/glquake_win9x_bench.py' "$i" "$arm"; printf ' %q' "${args[@]}"; echo
done
[ "${2:-}" = --go ] || { echo "printed only - add --go to run it"; exit 0; }

deploy_hold() {   # hold | release: the batch's own deployhold, by its own name only
  python3 - "$1" "$HOST" "$HOLDER" "$HOLD_MIN" <<'EOF'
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

check_arm() {   # $1 the arm, $2 its place: is its results.json what this plan says it is? non-zero = stop
  python3 - check "$1" "$R/arm${2}_$1.json" "$OURS_MD5" "$KIT_MD5" "$TARGET" <<'EOF'
import json, sys
arm, path, ours, kit, target = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], float(sys.argv[6])
ENV = {"FX_GLIDE_SWAPINTERVAL": "0"}
try:
    with open(path) as fh:
        j = json.load(fh)
except (OSError, ValueError) as e:
    print("!!! arm %s: no results.json (%s) - the runner stopped early, so the box state is unknown" % (arm, e))
    sys.exit(1)
meta, results, bad = j.get("meta") or {}, j.get("results") or [], []
if meta.get("env") != ENV:
    bad.append("the env recorded is %r, not %r" % (meta.get("env"), ENV))
g2 = meta.get("glide2x") or {}
md5 = lambda k: (g2.get(k) or {}).get("md5")
if md5("system") != kit:
    bad.append("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL is %s, not 3dfx's 3.02.02 kit %s" % (md5("system"), kit))
if md5("cwd") != "absent":
    bad.append("the batch's folder holds a GLIDE2X.DLL (%s)" % md5("cwd"))
staged = {k.upper(): (v or {}).get("md5") for k, v in (meta.get("staged") or {}).items()}
if arm == "k":
    if md5("beside_exe") != "absent":
        bad.append("a GLIDE2X.DLL is beside GLQUAKE.EXE (%s): not the tree as GAMESYNC left it" % md5("beside_exe"))
    if staged:
        bad.append("files were staged in a k arm: %r" % staged)
else:
    if [m for k, m in staged.items() if k.endswith("\\GLIDE2X.DLL")] != [ours] or len(staged) != 1:
        bad.append("our Glide 2 alone was not staged: %r" % staged)
    if md5("beside_exe") != ours:
        bad.append("GLIDE2X.DLL beside GLQUAKE.EXE read %s after staging, not %s" % (md5("beside_exe"), ours))
    after = meta.get("game_local_after") or {}
    if not after or not all((v or {}).get("ok") for v in after.values()):
        bad.append("NOT PUT BACK: %r - the next k arm would not run on the kit" % after)
wins = meta.get("windows_after")
for x in wins or ():
    if x.get("class") == "#32770":
        bad.append("a dialog is up after the arm: %r" % x.get("title"))
if not results:
    bad.append("no run came back")
for r in results:
    if r.get("left_running"):
        bad.append("%s: %s" % (r.get("demo"), r.get("note")))
    if r.get("env") != ENV:
        bad.append("%s: the run's env is %r" % (r.get("demo"), r.get("env")))
    fps = r.get("fps")
    print("   %s %s: %s%s" % (arm, r.get("demo"),
                             ("%.1f fps" % fps + (", %+.1f%% against %.1f" % (100.0 * (fps - target) / target, target)
                                                  if r.get("demo") == "demo1" else "")) if fps else "no number",
                             ("  !!! " + r["error"]) if r.get("error") else ""))
if wins is None:
    print("   warning: WINLIST could not be read after the arm")
else:
    print("   windows up after the arm: %d DOS box(es), %d dialog(s) - meta.windows_after in %s"
          % (sum(1 for x in wins if x.get("class") == "tty"), sum(1 for x in wins if x.get("class") == "#32770"), path))
for b in bad:
    print("!!! arm %s: %s" % (arm, b))
sys.exit(1 if bad else 0)
EOF
}

summarize() {   # every arm that came back, against 60.5: $R/summary.md, and printed. $1 why the batch
                # stopped (empty: it did not), $2 the arm that failed its check (0: none)
  python3 - summary "$R" "$TARGET" "$ARMS" "$1" "$2" <<'EOF'
import json, os, sys
R, target, arms, stopped, bad = sys.argv[2], float(sys.argv[3]), sys.argv[4].split(), sys.argv[5], int(sys.argv[6])
GLIDE = {"w": "ours (warm-up)", "k": "3dfx 3.02.02 kit", "g": "ours cff8df2d"}
rows, cells, reg = [], {}, None
for i, arm in enumerate(arms, 1):
    p = os.path.join(R, "arm%d_%s.json" % (i, arm))
    if not os.path.exists(p):
        continue
    with open(p) as fh:
        j = json.load(fh)
    if reg is None:
        reg = (j.get("meta") or {}).get("glide_registry")
    res = {r.get("demo"): r for r in j.get("results") or []}
    fps = {d: (res.get(d) or {}).get("fps") for d in ("demo1", "demo2")}
    err = "; ".join("%s: %s" % (d, res[d]["error"]) for d in sorted(res) if res[d].get("error"))
    if i == bad:
        err = "NOT COUNTED - it failed the plan's check" + ("; " + err if err else "")
    for d, v in fps.items():
        if v and arm != "w" and i != bad and not (res.get(d) or {}).get("error"):
            cells.setdefault((arm, d), []).append(v)
    rend = sorted({r.get("renderer") or "-" for r in res.values()})
    rows.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
        i, arm, GLIDE[arm], "%.1f" % fps["demo1"] if fps["demo1"] else "-",
        "%+.1f%%" % (100.0 * (fps["demo1"] - target) / target) if fps["demo1"] else "-",
        "%.1f" % fps["demo2"] if fps["demo2"] else "-", ", ".join(rend), err or ""))
md = ["# glq_nosound_1224 - GLQuake on .243, -nosound -nocdaudio, FX_GLIDE_SWAPINTERVAL=0",
      "", "Target: [S2] P166, demo1 640x480, %.1f fps. demo2 has no published figure." % target, "",
      "| # | arm | Glide 2 | demo1 fps | demo1 vs %.1f | demo2 fps | GL_RENDERER | errors |" % target,
      "|---|---|---|---|---|---|---|---|"] + rows + [""]
for arm in ("k", "g"):
    for d in ("demo1", "demo2"):
        v = cells.get((arm, d))
        if not v:
            md.append("- %s %s: no counted run" % (arm, d))
            continue
        m = sum(v) / len(v)
        md.append("- %s (%s) %s: mean %.1f fps over %d (%s)%s%s" % (
            arm, GLIDE[arm], d, m, len(v), ", ".join("%.1f" % x for x in v),
            ", %+.1f%% against %.1f" % (100.0 * (m - target) / target, target) if d == "demo1" else "",
            "; above 60 fps, so the swap did not wait for the 60 Hz retrace [I]" if m > 60.0 else ""))
md += ["", "FX_GLIDE_SWAPINTERVAL=0 was SET by C:\\Q1B\\RUN.BAT in every arm that passed the check "
       "(meta.env). The game does not show it.",
       "Glide's registry fallback on the box (what runs WITHOUT the env had): %s"
       % (json.dumps(reg) if reg is not None else "not recorded")]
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
for arm in $ARMS; do
  i=$((i + 1))
  deploy_hold hold > /dev/null || { stopped="before arm $i: the batch's hold could not be refreshed"; break; }
  mapfile -t args < <(run_args "$arm" "$i")
  log=$R/arm${i}_$arm.log
  echo "== $i $arm $(date +%H:%M:%S)"
  python3 scripts/benchmarks/glquake_win9x_bench.py "${args[@]}" > "$log" 2>&1 || echo "!!! arm $i $arm: the runner exited $?"
  rdir=$(grep -h '^results: ' "$log" | tail -1 | cut -d' ' -f2-)
  [ -n "$rdir" ] && [ -f "$rdir/results.json" ] && cp "$rdir/results.json" "$R/arm${i}_$arm.json"
  check_arm "$arm" "$i" || { bad=$i; stopped="after arm $i $arm: it is not what this plan says it is - see above"; break; }
done
summarize "$stopped" "$bad"
echo "done $(date +%H:%M:%S)"
[ -z "$stopped" ]
