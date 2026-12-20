#!/bin/bash
# glidelab tris on .124 (clean-room lane, 2026-12-20): what one triangle costs to SEND on the
# V5 6000 - grDrawTriangle, GR_TRIANGLES lists and strips of 2..64, timed to grFinish
# (glidelab.c do_tris). The question: is Glide's triangle path bound by the bus behind the
# HiNT bridge (then strips, which send one vertex a triangle, are the ICD's next lever) or by
# the CPU (then they are not)? One paced 640x480 open a session (glidelab_run.py gates it).
#   1. deployed Glide (system32 d2c099dc, 094 C), cfg 0 (one chip): RtCW's vertex (tex 2, Z),
#      then the small vertex (tex 0, no Z) - bytes against time;
#   2. the same Glide at cfg 5 (4-chip SLI, the benchmark config): does SLI cost per triangle?
#      With --tris-cull (the games' state) as well;
#   3. the TRILIST candidate 63ef9874 (five triangles a packet), uploaded beside glidelab, cfg 5.
# Ends at cfg 5 (the box's benchmark state); holds .124 off autodeploy throughout.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/tris
T=voodoo-cleanroom/vcr-kmd/tools
TL=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/glide3x_h5_trilist_c_63ef9874.dll
SYS='C:\WINDOWS\system32\glide3x.dll'
STAGED='C:\vcr\glidelab\trilist\glide3x.dll'
[ "$(md5sum < "$TL" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $TL is not 63ef9874"; exit 1; }
[ "$(md5sum < voodoo-cleanroom/vcr-kmd/out/glidelab.exe | cut -c1-8)" = "$(cat $D/glidelab.md5 | cut -c1-8)" ] \
  || { echo "!!! out/glidelab.exe is not the build named in $D/glidelab.md5"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 60 "glidelab tris (run_tris.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
run() {   # tag, then glidelab_run arguments
  local tag=$1; shift
  echo "== $tag: $*"
  python3 $T/glidelab_run.py 192.168.1.124 tris --res 640x480 --json-out $D/tris.jsonl "$@" \
    > $D/$tag.log 2>&1
  local rc=$?
  grep -E "plan:|glide |RESULT|\"kinds\"|error|REFUSED|refuse|banner|!!!" $D/$tag.log | cut -c1-400
  [ $rc = 0 ] || { echo "!!! $tag rc=$rc - stopping"; exit 1; }
  sleep 10
}
run c0_tex2   --cfg 0 --glide "$SYS"
run c0_tex0   --cfg 0 --glide "$SYS" --tris-tex 0 --tris-z 0
run c5_tex2   --cfg 5 --glide "$SYS"
run c5_cull   --cfg 5 --glide "$SYS" --tris-cull
python3 - "$TL" "$STAGED" <<'PY' || { echo "!!! staging the TRILIST candidate failed"; exit 1; }
import asyncio, hashlib, sys
sys.path.insert(0, ".")
from client.retro_protocol import RetroConnection
src, dst = sys.argv[1], sys.argv[2]
data = open(src, "rb").read()
async def go():
    c = RetroConnection("192.168.1.124", 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        await c.command_text("MKDIR " + dst.rsplit("\\", 1)[0])
        await c.send_command("UPLOAD " + dst, binary_payload=data)
        back = await c.command_binary("DOWNLOAD " + dst)
        ok = hashlib.md5(back).hexdigest() == hashlib.md5(data).hexdigest()
        print(f"staged {dst}: {hashlib.md5(back).hexdigest()[:8]} {'ok' if ok else 'WRONG'}")
        return ok
    finally:
        await c.close()
sys.exit(0 if asyncio.run(go()) else 1)
PY
run c5_trilist --cfg 5 --glide "$STAGED"
run c5_trilist_cull --cfg 5 --glide "$STAGED" --tris-cull
echo "done $(date +%H:%M:%S)"
