#!/usr/bin/env bash
# tnlreuse_wine.sh - check ICD 0.1.94's RETROGL_TNL_REUSE off the box: under
# Wine 8 (the local retro-wine:bookworm image) tools/tnlreuse_probe.c renders
# DOOM 3-shaped passes and every invalidation case through the ICD over a
# RECORDING fake glide3x (tools/glide3rec_gen.py: a Voodoo3 with no hardware,
# hashing every vertex the ICD sends), once with RETROGL_TNL_REUSE unset and
# once with it =1.
#
#   bash voodoo-cleanroom/tools/tnlreuse_wine.sh <icd.dll> [outdir]
#
# Exit 0 = every STEP line (the running hash of the vertex stream, the vertex
# and draw-call counts) is the same in both runs - reuse changed nothing the
# card would receive - AND the switch-on run's own "tnl reuse totals" line in
# C:\retrogl.log reports the counts the probe expects (EXPECT line): the
# passes were really reused, not just left alone. It proves nothing about
# speed, a real board, or Glide; only that the vertices are the same bits.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
[ -n "$ICD" ] && [ -f "$ICD" ] || { echo "usage: $0 <icd.dll> [outdir]"; exit 2; }
OUT="${2:-$HERE/out/tnlreuse_wine}"
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/results.txt
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/tnlreuse_probe.exe" "$HERE/tools/tnlreuse_probe.c" \
    -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, tnlreuse_probe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
for arm in off on; do
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  if [ "$arm" = on ]; then
    RETROGL_TNL_REUSE=1 timeout 180 wine tnlreuse_probe.exe retrogl.dll > "$arm.out" 2>/dev/null < /dev/null
  else
    timeout 180 wine tnlreuse_probe.exe retrogl.dll > "$arm.out" 2>/dev/null < /dev/null
  fi
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
done
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 1200 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh

python3 -I - "$OUT" "$(md5sum "$ICD" | cut -c1-32)" <<'PY'
import re, sys
from pathlib import Path
out, md5 = Path(sys.argv[1]), sys.argv[2]
def read(name):
    p = out / name
    return p.read_text(encoding="latin-1") if p.exists() else ""
off, on = read("off.out"), read("on.out")
lines = ["tnlreuse_wine: ICD md5 %s" % md5]
fail = []
steps_off = re.findall(r"^STEP .*$", off, re.M)
steps_on = re.findall(r"^STEP .*$", on, re.M)
for l in (re.findall(r"^(?:ICD|RESULT) .*$", off, re.M) + re.findall(r"^(?:ICD|RESULT) .*$", on, re.M)):
    lines.append("  " + l)
if not steps_off or len(steps_off) != len(steps_on):
    fail.append("the runs did not both finish (%d / %d steps)" % (len(steps_off), len(steps_on)))
for a, b in zip(steps_off, steps_on):
    same = a == b
    lines.append("%s off %s" % ("ok  " if same else "DIFF", a))
    if not same:
        lines.append("     on  %s" % b)
        fail.append("vertex stream differs at %s" % a.split()[1])
m = re.search(r"EXPECT keyed=(\d+) reused=(\d+) transformed=(\d+) client=(\d+) other=(\d+)", on)
log = read("on.icdlog")
t = re.search(r"tnl reuse totals: RETROGL_TNL_REUSE=1 - (\d+) draw\(s\) keyed: (\d+) reused the "
              r"draw before's transformed positions \((\d+) vertices not transformed again\), "
              r"(\d+) transformed .*?not keyed: (\d+) with positions in client memory, (\d+) other", log)
if not m:
    fail.append("no EXPECT line from the probe")
elif not t:
    fail.append("no 'tnl reuse totals' line in the switch-on run's C:\\retrogl.log")
else:
    want = tuple(int(x) for x in m.groups())
    got = (int(t.group(1)), int(t.group(2)), int(t.group(4)), int(t.group(5)), int(t.group(6)))
    lines.append("totals: keyed/reused/transformed/client/other = %s (expected %s); %s vertices "
                 "not transformed again" % (got, want, t.group(3)))
    if got != want:
        fail.append("the ICD's totals are not the probe's expectation")
for l in read("on.icdlog").splitlines():
    if "tnl reuse" in l:
        lines.append("  on : " + re.sub(r"^\[[^\]]*\]\s*", "", l)[:240])
for l in read("off.icdlog").splitlines():
    if "tnl reuse" in l:
        lines.append("  off: " + re.sub(r"^\[[^\]]*\]\s*", "", l)[:240])
if "tnl reuse totals" in read("off.icdlog"):
    fail.append("the switch-off run wrote a totals line")
lines.append("tnlreuse_wine: %s" % ("SAME VERTEX STREAM, REUSE COUNTED AS EXPECTED" if not fail
                                    else "FAILED: " + "; ".join(fail)))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
PY
