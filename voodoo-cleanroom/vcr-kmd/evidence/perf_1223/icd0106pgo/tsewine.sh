#!/bin/bash
# tsewine.sh - Serious Sam: The Second Encounter (staged v1.05) under Wine 8 on an ICD 0.1.106 build, for ONE
# question: which threads run ICD code in TSE (the thread-audit build, pgo_build.sh audit). Host only.
#
#   tsewine.sh <icd dll> <glide3x.dll> <name> [seconds]
#
# - the tree is a local copy of the staged library title (rsync from the read-only share, without _disc) in
#   build/cand-pgo/tsework/tse; the ICD goes in as Bin\opengl32.dll (Engine.dll LoadLibrary's OPENGL32.DLL
#   by name, so the exe's own folder wins) and a recording glide3x.dll beside it (any d3wine.sh run's rec/:
#   it is generated from 0.1.106's glide3x imports, the same for every build of it).
# - the CD check (NOTES.txt in the staged tree: SeriousSam.exe looks for <drive>:\Install\Bin\SeriousSam.exe
#   on a DRIVE_CDROM volume, no copy protection) is met the way the fleet meets it, with the disc's own files:
#   tsework/cd holds the disc's Install\Bin folder (7z x of _disc\SeriousSamTSE.iso), and the Wine prefix
#   maps d: to it as a cdrom drive. NOTES.txt names one file; a relay trace (2026-12-23) shows a SECOND walk
#   during engine start that opens D:\Install\Bin\EntitiesMP.dll, so the whole Bin folder is needed.
# - Scripts\pgoaudit.ini: windowed 640x480, OpenGL, the attract loop's demos (sam_bAutoPlayDemos), no intro.
#   v1.05 has no dem_strPostExec, so the game never quits by itself: after <seconds> (default 240) the
#   container is stopped. The audit table is rewritten every 300 swaps, so the last one survives the kill.
# - C:\pgo is <run>/pgo; the run's folder is build/cand-pgo/tsework/<name> (refused if it exists).
# Container icdpgo-tse-<name>, image retro-wine-gl:bookworm, --network none.
# The work tree (deleted after the 2026-12-23 audit; ~500 MB) is made from the READ-ONLY share by hand:
#   T=/mnt/retro-share/Files/Games-Library/SeriousSamSecondEncounter
#   rsync -a --exclude _disc "$T/" $X/tse/                     (the staged v1.05 tree, 487 MB)
#   7z x -o$X/cd "$T/_disc/SeriousSamTSE.iso" 'Install/Bin'    (the disc's Install\Bin, 15 MB)
#   i686-w64-mingw32-gcc -O2 -o $X/tools/drivetype.exe tse_tools/drivetype.c   (source in this folder)
# SeriousSam.exe in the tree and on the disc: md5 1056ad7cd4dc6883bad2c59a3eece21d (audit-4's run.txt).
set -euo pipefail
die() { echo "tsewine: $*" >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
case "$HERE" in */voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo) ;; *) die "refused: not in icd0106pgo";; esac
VC="${HERE%/vcr-kmd/evidence/perf_1223/icd0106pgo}"
X="$VC/build/cand-pgo/tsework"
[ $# -ge 3 ] || die "usage: tsewine.sh <icd dll> <glide3x.dll> <name> [seconds]"
ICD="$(readlink -f "$1")"; REC="$(readlink -f "$2")"; NAME="$3"; SECS="${4:-240}"
[[ "$NAME" =~ ^[a-z0-9-]+$ ]] || die "bad name $NAME"
[ -f "$ICD" ] && [ -f "$REC" ] || die "no $ICD or $REC"
[ -f "$X/tse/Bin/SeriousSam.exe" ] || die "no TSE tree in $X/tse"
[ -f "$X/cd/Install/Bin/SeriousSam.exe" ] || die "no CD-check file in $X/cd"
[ -f "$X/tools/drivetype.exe" ] || die "no $X/tools/drivetype.exe (GetDriveTypeA probe; source beside it)"
OUT="$X/$NAME"
[ -e "$OUT" ] && die "$OUT exists - pick another name"
mkdir -p "$OUT/pgo"
cp "$ICD" "$X/tse/Bin/opengl32.dll"
cp "$REC" "$X/tse/Bin/glide3x.dll"
printf '%s\r\n' '// tsewine.sh (icd0106pgo): windowed OpenGL, the attract-loop demos, no intro' \
  'sam_bAutoAdjustAudio=0;' 'sam_iGfxAPI=0;' 'sam_bFullScreen=0;' 'sam_iScreenSizeI=640;' 'sam_iScreenSizeJ=480;' \
  'gap_iSwapInterval=0;' 'sam_bAutoPlayDemos=1;' 'sam_strIntroLevel="";' 'dem_bProfile=1;' \
  'dem_bOnScreenDisplay=0;' > "$X/tse/Scripts/pgoaudit.ini"
# The tree ships no PersistentSymbols.ini, so the engine starts "for the first time" and InfoMessage()s that
# in a MessageBox that waits for OK (run audit-3 sat there for 200 s, log ending at "starting for the first
# time"). The engine includes this file before that check; plain assignments to declared symbols only.
printf '%s\r\n' '// tsewine.sh (icd0106pgo): not the first start; windowed 640x480 OpenGL' \
  'sam_bFirstStarted=0;' 'sam_iGfxAPI=0;' 'sam_bFullScreen=0;' 'sam_iScreenSizeI=640;' 'sam_iScreenSizeJ=480;' \
  > "$X/tse/Scripts/PersistentSymbols.ini"
{
  echo "tsewine.sh $NAME $(date -u +%FT%TZ), $SECS s"
  echo "icd $(md5sum < "$ICD" | cut -c1-32) $ICD"
  echo "glide3x.dll (recorder) $(md5sum < "$REC" | cut -c1-32) $REC"
  echo "SeriousSam.exe $(md5sum < "$X/tse/Bin/SeriousSam.exe" | cut -c1-32), CD-check file $(md5sum < "$X/cd/Install/Bin/SeriousSam.exe" | cut -c1-32)"
} > "$OUT/run.txt"
cat > "$OUT/run.sh" <<'EOS'
#!/bin/bash
export WINEDEBUG=-all HOME=/tmp/home WINEDLLOVERRIDES="opengl32=n,b;mscoree,mshtml=" GLIDE3REC_BOARD=napalm
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?" >> /o/run.txt
C=$WINEPREFIX/drive_c
ln -s /o/pgo $C/pgo
ln -sfn /cd $WINEPREFIX/dosdevices/d:
wine reg add 'HKLM\Software\Wine\Drives' /v 'd:' /t REG_SZ /d cdrom /f >/dev/null 2>&1
# the mount manager reads the drive types when it starts: restart the server so d: comes up as a cdrom
# (written after wineboot and left running, d: stayed a fixed disk and the game raised its CD check)
wineserver -k 2>/dev/null || true
sleep 2
echo "cd check: $(wine /tools/drivetype.exe 2>&1 | tr -d '\r' | head -1)" >> /o/run.txt
cd /tse
t0=$(date +%s)
wine 'Bin\SeriousSam.exe' +script 'Scripts\pgoaudit.ini' > /o/wine.out 2>&1 &
WPID=$!
st="?"
while :; do
  sleep 5
  el=$(( $(date +%s) - t0 ))
  if ! kill -0 $WPID 2>/dev/null; then wait $WPID; st="exited rc=$? after ${el}s"; break; fi
  if [ $el -ge "$SECS" ]; then st="stopped after ${el}s (still running, as v1.05 never quits by itself)"; break; fi
  if [ $el -ge 60 ] && [ ! -e /o/windows_60s.txt ]; then
    { for w in $(xdotool search --onlyvisible --name '' 2>/dev/null); do echo "$w $(xdotool getwindowname $w 2>/dev/null)"; done; } > /o/windows_60s.txt
    xwd -root -display :7 -silent -out /o/screen_60s.xwd 2>/dev/null || true
  fi
done
{ for w in $(xdotool search --onlyvisible --name '' 2>/dev/null); do echo "$w $(xdotool getwindowname $w 2>/dev/null)"; done; } > /o/windows_end.txt
xwd -root -display :7 -silent -out /o/screen_end.xwd 2>/dev/null || true
echo "tse: $st" >> /o/run.txt
cp /tse/SeriousSam.log /o/ 2>/dev/null || echo "(no SeriousSam.log)" >> /o/run.txt
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /o
exit 0
EOS
chmod +x "$OUT/run.sh"
t0=$(date +%s)
docker run --rm --init --network none --name "icdpgo-tse-$NAME" \
  -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" -e SECS="$SECS" \
  -v "$X/tse:/tse" -v "$X/cd:/cd:ro" -v "$X/tools:/tools:ro" -v "$OUT:/o" retro-wine-gl:bookworm /o/run.sh
echo "wall $(( $(date +%s) - t0 )) s (container)" >> "$OUT/run.txt"
cat "$OUT/run.txt"
ls -la "$OUT/pgo"
