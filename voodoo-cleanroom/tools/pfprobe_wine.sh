#!/usr/bin/env bash
# pfprobe_wine.sh - check our ICD's PIXEL-FORMAT CHOICE off the box: under
# Wine 8 (the local retro-wine:bookworm image) tools/pfprobe.c drives the ICD's
# own wglChoosePixelFormat / wglDescribePixelFormat over a fake retail glide3x
# (tools/glide3stub_gen.py: a Voodoo5 with no hardware behind it), on a 32-bpp
# and a 16-bpp X display, with RETROGL_COLOR16 unset / 0 / 1 / "1 " / yes, for
# Quake II's request (24/32, 0x25), a 16/16 one (Quake III r_colorbits 16) and
# a 32-bit + alpha + stencil one. It proves which format a game is HANDED -
# nothing about Glide, a board, a context or speed: no context is created.
#
#   bash voodoo-cleanroom/tools/pfprobe_wine.sh <icd.dll> [outdir] [--expect 0.1.89]
#
# Exit 0 = every scenario chose the format the rule says: ICD 0.1.90's
# RETROGL_COLOR16 by default, or with --expect 0.1.89 the remap before it (a
# 24/32-bit request is 32-bit on a Voodoo4/5 whatever the switch or display).
# A scenario whose X display did not come up at the depth it needs FAILS - it
# would prove nothing. results.txt holds every RESULT and the ICD's own
# wglChoosePixelFormat log lines.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD=""; OUT=""; EXPECT=0.1.90
while [ $# -gt 0 ]; do
  case "$1" in
    --expect) EXPECT="$2"; shift 2;;
    *) if [ -z "$ICD" ]; then ICD="$1"; else OUT="$1"; fi; shift;;
  esac
done
[ -n "$ICD" ] && [ -f "$ICD" ] || { echo "usage: $0 <icd.dll> [outdir] [--expect 0.1.89]"; exit 2; }
case "$EXPECT" in 0.1.90|0.1.89) ;; *) echo "--expect 0.1.90 or 0.1.89"; exit 2;; esac
OUT="${OUT:-$HERE/out/pfprobe_wine}"
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/results.txt
python3 -I "$HERE/tools/glide3stub_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3stub.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/pfprobe.exe" "$HERE/tools/pfprobe.c" -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"

# display :7 = Xvfb depth 24 (Windows sees 32 bpp), :8 = depth 16.
# env: - = unset, ~ = a space. request: colour depth alpha stencil dwFlags(hex).
# expect: the 1-based format number; dyn = 0.1.90's rule on the depth the
# display really had at the request (Wine may refuse the CDS).
cat > "$OUT/scenarios.txt" <<'EOS'
# name          disp env  cds  c  d  a s flags  0.1.90 0.1.89
d32_q2_unset    :7   -    0    24 32 0 0 25     6      6
d32_q2_on       :7   1    0    24 32 0 0 25     6      6
d32_q3_on       :7   1    0    16 16 0 0 25     2      2
cds16_q2_on     :7   1    16   24 32 0 0 25     dyn    6
d16_q2_unset    :8   -    0    24 32 0 0 25     6      6
d16_q2_off0     :8   0    0    24 32 0 0 25     6      6
d16_q2_on       :8   1    0    24 32 0 0 25     2      6
d16_q2_onsp     :8   1~   0    24 32 0 0 25     2      6
d16_q2_yes      :8   yes  0    24 32 0 0 25     6      6
d16_q3_unset    :8   -    0    16 16 0 0 25     2      2
d16_q3_on       :8   1    0    16 16 0 0 25     2      2
d16_sdl_unset   :8   -    0    32 24 8 8 25     6      6
d16_sdl_on      :8   1    0    32 24 8 8 25     4      6
EOS

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, pfprobe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
Xvfb :8 -screen 0 1024x768x16 -nolisten tcp >/dev/null 2>&1 &
sleep 2
DISPLAY=:7 WINEPREFIX=/tmp/wp7 timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot :7 rc=$?"
DISPLAY=:8 WINEPREFIX=/tmp/wp8 timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot :8 rc=$?"
grep -v '^#' scenarios.txt | while read name disp env cds c d a s f e90 e89; do
  [ -n "$name" ] || continue
  pfx=/tmp/wp${disp#:}
  rm -f "$pfx/drive_c/retrogl.log"
  if [ "$env" = "-" ]; then
    DISPLAY=$disp WINEPREFIX=$pfx timeout 120 wine pfprobe.exe retrogl.dll \
      "$cds" "$c" "$d" "$a" "$s" "$f" > "$name.out" 2>/dev/null < /dev/null
  else
    v=$(printf '%s' "$env" | tr '~' ' ')
    DISPLAY=$disp WINEPREFIX=$pfx RETROGL_COLOR16="$v" timeout 120 wine pfprobe.exe retrogl.dll \
      "$cds" "$c" "$d" "$a" "$s" "$f" > "$name.out" 2>/dev/null < /dev/null
  fi
  echo "$name rc=$?"
  cp "$pfx/drive_c/retrogl.log" "$name.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$name.icdlog"
done
DISPLAY=:7 WINEPREFIX=/tmp/wp7 wineserver -k 2>/dev/null
DISPLAY=:8 WINEPREFIX=/tmp/wp8 wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 1200 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh

python3 -I - "$OUT" "$EXPECT" "$(md5sum "$ICD" | cut -c1-32)" <<'PY'
import json, re, sys
from pathlib import Path
out, expect, md5 = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
col = 9 if expect == "0.1.90" else 10
want_bpp = {":7": 32, ":8": 16}
lines = ["pfprobe_wine: ICD md5 %s, checked against the %s rule" % (md5, expect)]
fail = 0
for row in (out / "scenarios.txt").read_text().splitlines():
    if not row.strip() or row.startswith("#"):
        continue
    r = row.split()
    name, disp, env = r[0], r[1], r[2].replace("~", " ")
    raw = (out / (name + ".out")).read_text(encoding="latin-1") if (out / (name + ".out")).exists() else ""
    m = re.search(r"RESULT (\{.*\})", raw)
    res = json.loads(m.group(1)) if m else {}
    bpp = res.get("bpp_at_request")
    want = r[col]
    if want == "dyn":
        want = 2 if isinstance(bpp, int) and 1 <= bpp <= 16 else 6
    want = int(want)
    why = []
    if res.get("bpp_before") != want_bpp[disp]:
        why.append("display %s came up at %s bpp, not %d - proves nothing"
                   % (disp, res.get("bpp_before"), want_bpp[disp]))
    if res.get("chosen") != want:
        why.append("chose #%s, the rule says #%d" % (res.get("chosen"), want))
    fail += bool(why)
    lines.append("%s %-14s env=%-6s display %s bpp at the request -> #%s (colour %s, Z %s, stencil %s, "
                 "alpha %s)%s" % ("FAIL" if why else "ok  ", name, repr(env) if env != "-" else "unset",
                                  bpp, res.get("chosen"), res.get("color"), res.get("depth"),
                                  res.get("stencil"), res.get("alpha"),
                                  (" - " + "; ".join(why)) if why else ""))
    lines.append("       RESULT " + (m.group(1) if m else "(none)"))
    log = (out / (name + ".icdlog")).read_text(encoding="latin-1") if (out / (name + ".icdlog")).exists() else ""
    for l in log.splitlines():
        if "wglChoosePixelFormat:" in l:
            lines.append("       " + re.sub(r"^\[[^\]]*\]\s*", "", l))
lines.append("pfprobe_wine: %s" % ("ALL SCENARIOS MATCH" if not fail else "%d SCENARIO(S) FAILED" % fail))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(l for l in lines if not l.startswith("       ")))
sys.exit(1 if fail else 0)
PY
