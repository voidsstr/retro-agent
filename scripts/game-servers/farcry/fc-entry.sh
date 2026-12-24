#!/bin/bash
# Far Cry 1.4 DEDICATED SERVER, on the dev host, under Wine in a container.
#
# WHY THIS IS SCRIPTED THE WAY IT IS
# ----------------------------------
# FarCry_WinSV.exe prints:
#     "To run a dedicated server you should save a server-profile in the game."
# and that sentence has been read here for a year as "a human must create a
# server in the game once, then copy Profiles/server back into the tree".
# It is only HALF true.  The same banner lists the two commands it accepts:
#     SProfile_run <profilename>   .. run a saved profile
#     start_server <map>           .. start a different map
# `start_server` needs NO PROFILE AT ALL.  Measured 2026-08-31: typing
# `g_gametype FFA` then `start_server mp_monkeybay` into the console took the
# server from "no ports" to `Precaching level ... done` with UDP 49001 bound.
# So the profile is a convenience, not a prerequisite, and Far Cry can be hosted
# with nobody at a keyboard.
#
# The console is a Win32 edit control, so the commands are typed into it with
# xdotool rather than passed on the command line - FarCry_WinSV takes no
# +command argument.  That is ugly and it is also the whole difference between
# "needs a human once" and "a service that comes back after a reboot".
set -uo pipefail
export WINEPREFIX="${WINEPREFIX:-/tmp/wp}"
export WINEDEBUG="${WINEDEBUG:--all}"
FC_MAP="${FC_MAP:-mp_monkeybay}"
FC_GAMETYPE="${FC_GAMETYPE:-FFA}"
FC_HOSTNAME="${FC_HOSTNAME:-NSC Retro Fleet Far Cry}"
FC_MAXPLAYERS="${FC_MAXPLAYERS:-8}"

wineboot -i >/dev/null 2>&1
cd /game || exit 1
wine Bin32/FarCry_WinSV.exe &

# Wait for the console window, then drive it.  DISPLAY is whatever xvfb-run
# picked - do not hardcode :99, it is not always free.
for i in $(seq 1 60); do
    W=$(xdotool search --name "Far Cry dedicated server" 2>/dev/null | head -1)
    [ -n "$W" ] && break
    sleep 2
done
if [ -z "${W:-}" ]; then
    echo "[fc-entry] FAILED: the dedicated-server console window never appeared." >&2
    echo "[fc-entry] The server is NOT hosting.  Do not read the container staying" >&2
    echo "[fc-entry] up as success." >&2
else
    sleep 8
    # TYPE WITH XTEST, NOT XSendEvent.  `xdotool type --window <id>` posts
    # synthetic events straight at the window and the Win32 edit control under
    # Wine receives them WITHOUT MODIFIER STATE: measured 2026-08-31, the
    # console echoed `start-server mp-monkeybay` and `g-gametype ffa` - every
    # underscore had become a hyphen and every capital had become lower case -
    # and answered "Unknown command" four times while the container went on
    # looking perfectly healthy.  Focusing the window and letting xdotool drive
    # the real X input pipeline (no --window) sends proper Shift-downs.
    xdotool windowactivate --sync "$W" 2>/dev/null
    xdotool windowfocus "$W" 2>/dev/null
    sleep 1
    for cmd in "sv_maxplayers $FC_MAXPLAYERS" "g_gametype $FC_GAMETYPE" \
               "start_server $FC_MAP"; do
        xdotool type --delay 80 "$cmd"
        xdotool key Return
        sleep 2
    done
    echo "[fc-entry] issued: g_gametype $FC_GAMETYPE ; start_server $FC_MAP"
fi
exec wineserver -w
