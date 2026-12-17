#!/bin/sh
# 3dfx Control Panel 2.4.3 (the cube map help) under Wine, off the box.
# /report of the 2.4.2 and 2.4.3 exes in one prefix with no images and nothing stored
# (<dir>/report_2.4.2.txt, <dir>/report_2.4.3.txt), then the 2.4.3 GUI's OpenGL tab with
# the pointer on the Cube maps list, so its tooltip shows (<dir>/gui_2.4.3_cube_help.xwd).
# Inputs: <dir>/bin/3dfxctl_242.exe and <dir>/bin/3dfxctl_243.exe.
#   docker run --rm --network none -v <dir>:/w retro-wine:bookworm sh /w/run_2.4.3.sh
#   python3 ../20261216_wine/xwd2png.py <dir>/gui_2.4.3_cube_help.xwd
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
mkdir -p $C/RETRO_AGENT
cd $C/RETRO_AGENT
for v in 242 243; do
  cp /w/bin/3dfxctl_$v.exe 3dfxctl.exe
  rm -f $C/report.txt
  timeout 180 wine 3dfxctl.exe /vcr /report 'C:\report.txt' >/dev/null 2>&1; echo "panel $v rc=$?"
  timeout 60 wineserver -w
  cp $C/report.txt /w/report_2.4.${v#24}.txt 2>/dev/null || echo "no report $v"
done
wine 3dfxctl.exe /vcr >/dev/null 2>&1 &
sleep 15
xdotool mousemove 493 217 click 1                       # the OpenGL tab
sleep 2
xdotool mousemove 818 400 click --repeat 7 --delay 80 5 # scroll: Cube maps at the top
sleep 2
xdotool mousemove 520 262; sleep 0.3
xdotool mousemove 524 265; sleep 0.3
xdotool mousemove 526 266; sleep 3                      # on its list: the tooltip
xwd -root -silent -out /w/gui_2.4.3_cube_help.xwd
wineserver -k
chown -R 1000:1000 /w 2>/dev/null || true
