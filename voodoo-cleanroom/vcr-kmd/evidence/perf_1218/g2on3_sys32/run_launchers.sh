#!/bin/bash
# g2on3 as .124's system32 glide2x.dll (2902ff25; AmigaMerlin's kept as glide2x_am31.dll): each Glide 2
# title from its own "- Voodoo" desktop launcher, fbshot --clut after 40 s, WM_CLOSE, then the game's log.
set -u
cd "$(dirname "$0")" || exit 1
run() { # label dir bat image log
  python3 clut_run.py "$1" --dir "$2" --bat "$3" --image "$4" --settle 40
  python3 - "$1" "$5" <<'PY'
import asyncio, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    st, d = await c.send_command('DOWNLOAD ' + sys.argv[2], timeout=60)
    open(sys.argv[1] + '/game.log', 'wb').write(d); await c.close()
asyncio.run(m())
PY
  grep -a -E "Found Glide|grSstOpen|Critical|Shutting down Glide" "$1/game.log" | head -8
  sleep 10
}
run ug_launcher 'C:\Games\UnrealGold' 'Play Unreal Gold - Voodoo.bat' Unreal.exe 'C:\Games\UnrealGold\System\Unreal.log'
run ut_launcher 'C:\Games\UnrealTournament436' 'Play Unreal Tournament 436 - Voodoo.bat' UnrealTournament.exe 'C:\Games\UnrealTournament436\System\UnrealTournament.log'
run dx_launcher 'C:\Games\DeusEx' 'Play Deus Ex.bat' DeusEx.exe 'C:\Games\DeusEx\System\DeusEx.log'
echo "done $(date +%H:%M:%S)"
