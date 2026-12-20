#!/bin/bash
# H9 (AmigaMerlin removal step 2, clean-room lane, hand-driven, user-requested): retire .124's
# system32\3dfxSpl2.dll to 3dfxSpl2_am31.dll, one clean boot, then the Glide 2 gate - UT 436, Unreal
# Gold, Deus Ex and Carmageddon 2 each from its own launcher: it starts, reaches the foreground,
# renders (fbshot at 60 s) and closes on WM_CLOSE (title_run.py; a title that ignores WM_CLOSE is
# ended here and the gate says so). Then the check again: the original gone, the kept copy intact.
# Rollback: python3 h9_spl2.py rollback (a FILECOPY back; nothing loads the file, no reboot needed).
# Never touches 3dfxOGL.dll, 3dfxvs.dll, 3dfxvsm.sys or a service key (steps 3 and 5).
set -u
cd "$(dirname "$0")" || exit 1
ROOT=$(git rev-parse --show-toplevel)
H=192.168.1.124
G2=2902ff25            # system32 glide2x.dll = our g2on3 (perf_1218/g2on3_sys32)
TR=../../perf_1218/g2on3_sys32/title_run.py
hold() { python3 "$ROOT/scripts/fleet/deployhold.py" hold $H "$1" "h9_gate.sh pid $$ (AmigaMerlin removal H9)" >/dev/null; }
echo "start $(date +%H:%M:%S)"
hold 90
python3 h9_spl2.py check || { echo "!!! check failed"; exit 1; }
python3 h9_spl2.py retire || { echo "!!! retire refused or failed - nothing else done"; python3 "$ROOT/scripts/fleet/deployhold.py" release $H; exit 1; }
echo "safe-reboot $(date +%H:%M:%S)"
python3 "$ROOT/scripts/fleet/safe-reboot.py" $H || { echo "!!! safe-reboot rc=$?"; exit 1; }
sleep 150
python3 - <<'PY'
import asyncio, json, sys, time
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    t0 = time.time()
    while True:
        c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
        st = json.loads(await c.command_text('GAMESYNC STATUS')); await c.close()
        if st.get('state') not in ('sizing', 'copying') or time.time() - t0 > 1800:
            print('GAMESYNC', st.get('state'), st.get('current_title')); return
        print('GAMESYNC copying', st.get('current_title'), '- waiting'); await asyncio.sleep(30)
asyncio.run(m())
PY
gate() { # label dir bat image [log]
  hold 30
  python3 "$TR" "$1" $G2 "$2" "$3" "$4" "${5:-}" &
  local trp=$!
  sleep 45     # the game's modules while it runs: no AmigaMerlin file may be among them
  python3 h9_modules.py "$4" "$1"
  wait $trp
  python3 - "$4" <<'PY'
import asyncio, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    if sys.argv[1].lower() in (await c.command_text('PROCLIST')).lower():
        print('!!! %s ignored WM_CLOSE - ending it' % sys.argv[1])
        print(await c.command_text('EXEC cmd /c taskkill /f /im "%s" 2>&1' % sys.argv[1]))
    await c.close()
asyncio.run(m())
PY
  [ -f "$1/game.log" ] && grep -a -E "Found Glide|grSstOpen|Critical|Shutting down Glide" "$1/game.log" | head -6
  sleep 15
}
gate h9_ut   'C:\Games\UnrealTournament436' 'Play Unreal Tournament 436 - Voodoo.bat' UnrealTournament.exe 'C:\Games\UnrealTournament436\System\UnrealTournament.log'
gate h9_ug   'C:\Games\UnrealGold' 'Play Unreal Gold - Voodoo.bat' Unreal.exe 'C:\Games\UnrealGold\System\Unreal.log'
gate h9_dx   'C:\Games\DeusEx' 'Play Deus Ex.bat' DeusEx.exe 'C:\Games\DeusEx\System\DeusEx.log'
gate h9_c2   'C:\Games\Carmageddon2' 'Play Carmageddon 2 - Voodoo.bat' CARMA2_HW.EXE
mv h9_check.json h9_check_before.json 2>/dev/null
python3 h9_spl2.py check
mv h9_check.json h9_check_after.json 2>/dev/null
python3 "$ROOT/scripts/fleet/deployhold.py" release $H
echo "done $(date +%H:%M:%S)"
