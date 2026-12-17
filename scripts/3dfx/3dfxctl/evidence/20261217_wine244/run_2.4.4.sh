#!/bin/sh
# 3dfx Control Panel 2.4.4 (ICD 0.1.95's Vertex buffers row; the cube map, statistics and
# reuse helps) under Wine, off the box. /report of the 2.4.3 and 2.4.4 exes in one prefix
# with no images and nothing stored (<dir>/report_2.4.3.txt, <dir>/report_2.4.4.txt), then
# the 2.4.4 GUI's OpenGL tab scrolled to its end: as it is (<dir>/gui_2.4.4_gl_end.xwd), and
# with the pointer on each list in HOVER ("x,y:name ...", <dir>/gui_2.4.4_<name>.xwd).
# Inputs: <dir>/bin/3dfxctl_243.exe and <dir>/bin/3dfxctl_244.exe.
#   docker run --rm --network none -e HOVER="..." -v <dir>:/w retro-wine:bookworm sh /w/run_2.4.4.sh
#   python3 ../20261216_wine/xwd2png.py <dir>/gui_2.4.4_*.xwd
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
mkdir -p $C/RETRO_AGENT
cd $C/RETRO_AGENT
for v in 243 244; do
  cp /w/bin/3dfxctl_$v.exe 3dfxctl.exe
  rm -f $C/report.txt
  timeout 180 wine 3dfxctl.exe /vcr /report 'C:\report.txt' >/dev/null 2>&1; echo "panel $v rc=$?"
  timeout 60 wineserver -w
  cp $C/report.txt /w/report_2.4.${v#24}.txt 2>/dev/null || echo "no report $v"
done
wine 3dfxctl.exe /vcr >/dev/null 2>&1 &
sleep 15
xdotool mousemove 493 217 click 1                        # the OpenGL tab
sleep 2
xdotool mousemove 818 400 click --repeat 40 --delay 60 5 # scroll to the tab's end
sleep 2
xdotool mousemove 1010 750; sleep 2
xwd -root -silent -out /w/gui_2.4.4_gl_end.xwd
for h in $HOVER; do
  xy=${h%%:*}; name=${h#*:}; x=${xy%%,*}; y=${xy#*,}
  xdotool mousemove 1010 750; sleep 1.5                  # off any control: the tip closes
  xdotool mousemove $((x - 6)) $((y - 4)); sleep 0.3
  xdotool mousemove $((x - 2)) $((y - 1)); sleep 0.3
  xdotool mousemove $x $y; sleep 3                       # on the list: the tooltip
  xwd -root -silent -out /w/gui_2.4.4_$name.xwd
done
wineserver -k
chown -R 1000:1000 /w 2>/dev/null || true
