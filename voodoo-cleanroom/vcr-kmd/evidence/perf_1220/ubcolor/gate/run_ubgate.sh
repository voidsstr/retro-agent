#!/bin/bash
# The ICD UBCOLOR / STRIPS=2 gate on .124, and the TRILIST gate's Counter-Strike 1.6 arm (clean-room
# lane, 2026-12-20). perf_1220/ubcolor measured RETROGL_UBCOLOR at +2.8 % (Quake III) and +2.9 % (RtCW)
# at 1024x768x16 with the same pixels, and +4.0 / +6.9 % with RETROGL_STRIPS=2 as well. Before either
# can be the ICD's default it has to run, off against on, in the other titles that reach this ICD.
# Candidate 0.1.103-ubcolor1 (b8beea1c, fork retro3dfx-0103-ubcolor dfcd559), cfg 5 throughout:
#   1. Quake II 1024x768x16 (quake2:retrogl, game-local retrogl.dll): off / UBCOLOR / both, three
#      times, a warm-up first. This round's safe-reboot is the gate's one clean boot. ref_gl draws in
#      immediate mode, so the deferral should never fire.
#   2. DOOM 3 640x480x32 (doom3:retrogl, system ICD, the TRILIST gate's settings): off against both
#      on, twice. The accept check refuses a DOOM 3 state, so no bytes should reach the emit; the
#      strips may fire (indexed GL_TRIANGLES).
#   3. Counter-Strike 1.6 1024x768x32 (cs16): its bench class stages no ICD, so the candidate is put
#      in as the system ICD first and the ICD log cleared. Off against both, three runs each: the box
#      pages or not from run to run (256 MB RAM), so the best run of each arm is the reading.
#   4. Serious Sam TSE 1024x768x32 at its Speed preset (serioussam2:opengl-speed, system ICD), the
#      CPU-bound title (perf_1215: about 92 % of its frame): off / UBCOLOR / both, twice.
#   Each title is its own round, so the ICD log its runs leave is fetched (icdlog.py) before the next
#   round clears it. "ubcolor totals:" says whether the bytes reached the emit; "strip totals:" says
#   how many triangles went as strips; a "ubcolor:" line at all says the candidate drew.
#   5. Quake II pictures: off / UBCOLOR / both, two runs each (v56k_shots.py, the engine's own
#      screenshots at fixed demo frames), judged by ../../trilist/gate/cmp_tl.py.
#   6. 0.1.100 (aa5b20e2) back as the system ICD and as the games' retrogl.dll, read back.
#   7. TRILIST, Counter-Strike 1.6 (perf_1220/trilist "Status", part 2): ICD 0.1.100, the candidate
#      h5 Glide 63ef9874 beside hl.exe (localglide.py), FX_GLIDE_TRILIST=0 (the deployed path)
#      against unset (the list), three runs each; the ICD log must name the game-local glide3x.dll;
#      then the copy removed and the box checked as the TRILIST gate left it (box_state.py).
# Holds .124 off autodeploy for the whole gate (the rounds leave an outer hold alone).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
DT=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/opengl32_retail_v0.1.103ubcolor1.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/glide3x_h5_trilist_c_63ef9874.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
CS=C:\\Games\\CounterStrike16
[ "$(md5sum < "$DT" | cut -c1-8)" = b8beea1c ] || { echo "!!! $DT is not b8beea1c"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
echo "start $(date +%H:%M:%S)"
# the box as the chains before this one leave it: ICD 0.1.100 everywhere, system32 Glide d2c099dc, no
# game-local glide3x.dll - anything else means an earlier stage did not finish, and nothing runs
python3 $TG/box_state.py > $G/box_state_before.txt 2>&1 \
  || { cat $G/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 300 "UBCOLOR gate + TRILIST CS 1.6 (run_ubgate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

round() {   # round <name> <cells file> <reboot|no-reboot> [env assignment...]
  local name=$1 cells=$2 rb=$3; shift 3
  local nr=""; [ "$rb" = no-reboot ] && nr="--no-reboot"
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 $nr --no-shots \
    --cell-timeout 2400 --cells-file $G/$cells --outdir $G/round_$name > $G/round_$name.log 2>&1 \
    || echo "!!! round $name rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $G/round_$name.log
}

# 1-2: the clean-room classes stage the candidate themselves (V56K_CLEANROOM_ICD)
round q2 cells_q2.json reboot V56K_CLEANROOM_ICD=$DT
python3 $G/icdlog.py fetch $G/icdlog_q2.log --want-ubcolor || echo "!!! icdlog q2"
round d3 cells_d3.json no-reboot V56K_CLEANROOM_ICD=$DT
python3 $G/icdlog.py fetch $G/icdlog_d3.log --want-ubcolor || echo "!!! icdlog d3"
# 3-4: the candidate as the system ICD (DOOM 3's round left it there; installed again and read back,
# so these rounds never depend on that), the log cleared, then one block a run in cell order
python3 $RESTORE --icd $DT --want b8beea1c || { echo "!!! the candidate could not be installed - CS and TSE not run"; exit 1; }
python3 $G/icdlog.py clear || echo "!!! icdlog clear (cs)"
round cs cells_cs.json no-reboot
python3 $G/icdlog.py fetch $G/icdlog_cs.log --want-ubcolor || echo "!!! icdlog cs"
python3 $G/icdlog.py clear || echo "!!! icdlog clear (tse)"
round tse cells_tse.json no-reboot
python3 $G/icdlog.py fetch $G/icdlog_tse.log --want-ubcolor || echo "!!! icdlog tse"
# 5: Quake II pictures, interleaved
for i in 1 2; do
  for arm in off ub s2ub; do
    x=""
    [ $arm = ub ] && x="--env RETROGL_UBCOLOR=1"
    [ $arm = s2ub ] && x="--env RETROGL_STRIPS=2 --env RETROGL_UBCOLOR=1"
    V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 \
      --games quake2 --res 1024x768 --depth 16 --no-reboot --stack retrogl $x --outdir $G/shots_q2_$arm$i \
      > $G/shots_q2_$arm$i.log 2>&1 || echo "!!! q2 shots $arm$i rc=$?"
    tail -2 $G/shots_q2_$arm$i.log
  done
done
python3 $TG/cmp_tl.py --arm off $G/shots_q2_off1 $G/shots_q2_off2 --arm ub $G/shots_q2_ub1 $G/shots_q2_ub2 \
  | tee $G/cmp_q2_ub.txt
python3 $TG/cmp_tl.py --arm off $G/shots_q2_off1 $G/shots_q2_off2 --arm s2ub $G/shots_q2_s2ub1 $G/shots_q2_s2ub2 \
  | tee $G/cmp_q2_s2ub.txt
# 6: the release back everywhere
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
# 7: TRILIST in Counter-Strike 1.6 (ICD 0.1.100 now; the round stages nothing)
if python3 $G/localglide.py stage "$CS" $GC 63ef9874; then
  python3 $G/icdlog.py clear || echo "!!! icdlog clear (cs trilist)"
  round cs_trilist cells_cs_trilist.json no-reboot
  python3 $G/icdlog.py fetch $G/icdlog_cs_trilist.log || echo "!!! icdlog cs trilist"
  grep -ic "glide3x.dll  : C:\\\\Games\\\\CounterStrike16\\\\glide3x.dll" $G/icdlog_cs_trilist.log \
    | sed 's/^/runs that loaded the game-local glide3x.dll (of 7): /'
  python3 $G/localglide.py unstage "$CS" || echo "!!! the TRILIST copy is STILL beside hl.exe"
else
  echo "!!! TRILIST copy not staged - the CS 1.6 TRILIST arm not run"
fi
python3 $TG/box_state.py | tee $G/box_state_after.txt
echo "done $(date +%H:%M:%S)"
