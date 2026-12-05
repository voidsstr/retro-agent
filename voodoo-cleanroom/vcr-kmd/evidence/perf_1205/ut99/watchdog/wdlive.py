"""wdlive.py <ip> <step> - the ARMED native watchdog, tested live on a box.

Steps (run in order; each prints what it saw and exits non-zero on a surprise):
  pre      : batch loop running? agent pid? upload agentwd_t.exe, start it armed
             with short timings beside the batch loop (the safety net)
  gone     : kill the agent (detached, 2 s later); wait for it to come back;
             show the test log
  notlisten: kill the agent AND start a fake retro_agent.exe (a renamed
             ping.exe) that listens on nothing; the watchdog must kill the fake
             and start the real agent
  post     : stop the test instance by pid, save its log, clean up

The batch loop keeps running throughout: if the native watchdog fails to bring
the agent back, the batch loop does (its 90 s + 20 s cycle).
"""
import asyncio
import json
import sys
import time
from pathlib import Path

REPO = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

HERE = Path(__file__).resolve().parent
EVID = REPO / 'voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/watchdog'
SECRET = 'retro-agent-secret'
T_EXE = r'C:\RETRO_AGENT\agentwd_t.exe'
T_LOG = r'C:\RETRO_AGENT\agentwd_t.log'
ARGS = f'-firstlook 30000 -period 30000 -recheck 20000 -gonewait 30000 -log {T_LOG}'   # the armed floors
SWAP = r'C:\WDTEST\swap.bat'


async def cmd(ip, c, timeout=60, payload=None):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=15)
    try:
        st, d = await con.send_command(c, timeout=timeout, binary_payload=payload)
        return st, d
    finally:
        await con.close()


async def text(ip, c, timeout=60):
    st, d = await cmd(ip, c, timeout)
    return d.decode('ascii', errors='replace')


async def procs(ip):
    return json.loads(await text(ip, 'PROCLIST'))


def named(ps, name):
    return [p for p in ps if str(p.get('name', '')).lower().rsplit('\\', 1)[-1] == name]


async def agent_pid(ip):
    out = await text(ip, "EXEC wmic process where \"name='retro_agent.exe'\" get ExecutablePath,ProcessId,Priority")
    print('   ', ' | '.join(l.strip() for l in out.replace('\r', '').splitlines() if l.strip()))
    rows = [l.split() for l in out.replace('\r', '').splitlines()[1:] if l.strip()]
    real = [r for r in rows if r[0].lower() == r'c:\retro_agent\retro_agent.exe']
    return int(real[0][-1]) if len(real) == 1 else None


async def wait_back(ip, since, limit=300):
    """Seconds until a protocol-level PING answers again (a TCP accept is not liveness)."""
    while time.time() - since < limit:
        try:
            con = RetroConnection(ip, 9898)
            await con.connect(SECRET, timeout=4)
            st, d = await con.send_command('PING', timeout=5)
            await con.close()
            if d.startswith(b'PONG'):
                return time.time() - since
        except Exception:
            pass
        await asyncio.sleep(2)
    return None


async def show_log(ip):
    st, d = await cmd(ip, f'DOWNLOAD {T_LOG}')
    t = d.decode('ascii', errors='replace')
    print('    --- test log ---\n    ' + '\n    '.join(t.replace('\r', '').splitlines()[-12:]))
    return t


async def batch_loops(ip):
    out = await text(ip, "EXEC wmic process where \"name='cmd.exe'\" get CommandLine,ProcessId")
    return [l for l in out.replace('\r', '').splitlines() if 'agentwd.cmd' in l.lower()]


async def main(ip, step):
    if step == 'pre':
        loops = await batch_loops(ip)
        print('batch loop(s):', loops)
        if len(loops) != 1:
            print('ABORT: the batch loop safety net is not running exactly once'); return 2
        if named(await procs(ip), 'agentwd_t.exe'):
            print('ABORT: a test instance already runs'); return 2
        pid = await agent_pid(ip)
        print('agent pid', pid)
        exe = (REPO / 'agent/tools/agentwd.exe').read_bytes()
        await cmd(ip, f'DELETE {T_LOG}')
        st, d = await cmd(ip, f'UPLOAD {T_EXE}', payload=exe)
        st, back = await cmd(ip, f'DOWNLOAD {T_EXE}')
        assert back == exe, 'upload did not read back'
        print(await text(ip, f'LAUNCH start "" {T_EXE} {ARGS}'))
        await asyncio.sleep(4)
        t = named(await procs(ip), 'agentwd_t.exe')
        print('test instance:', t)
        await show_log(ip)
        await asyncio.sleep(70)                     # two healthy looks: nothing may be logged
        print('after 70 s (two healthy looks):')
        await show_log(ip)
        return 0 if len(t) == 1 else 2

    if step in ('gone', 'notlisten'):
        pid = await agent_pid(ip)
        if not pid:
            print('ABORT: cannot identify the agent pid'); return 2
        if not named(await procs(ip), 'agentwd_t.exe'):
            print('ABORT: the test instance is not running'); return 2
        if step == 'gone':
            bat = ('@echo off\r\nping -n 3 127.0.0.1 >nul\r\ntaskkill /f /pid %1\r\n')
        else:
            await text(ip, r'EXEC cmd /c mkdir C:\WDTEST')
            await text(ip, r'EXEC cmd /c copy /Y C:\WINDOWS\system32\ping.exe C:\WDTEST\retro_agent.exe')
            bat = ('@echo off\r\nping -n 3 127.0.0.1 >nul\r\ntaskkill /f /pid %1\r\n'
                   'start "" /min C:\\WDTEST\\retro_agent.exe -n 400 127.0.0.1\r\n')
        await text(ip, r'EXEC cmd /c mkdir C:\WDTEST')
        await cmd(ip, f'UPLOAD {SWAP}', payload=bat.encode('ascii'))
        t0 = time.time()
        print(await text(ip, f'EXEC cmd /c start "" /min {SWAP} {pid}'))
        await asyncio.sleep(6)
        back = await wait_back(ip, t0)
        print(f'agent answers PING again after {back and round(back)} s (kill at ~2 s)')
        if back is None:
            print('NOT BACK - the batch loop safety net should restart it within ~2 min'); return 2
        newpid = await agent_pid(ip)
        print('new agent pid', newpid, '(was', pid, ')')
        if step == 'notlisten':
            fakes = [p for p in named(await procs(ip), 'retro_agent.exe') if p.get('pid') != newpid]
            print('fake retro_agent.exe left:', fakes)
        w = json.loads(await text(ip, 'WINLIST'))
        print('    foreground:', w.get('foreground'))
        for x in w.get('windows', []):
            if 'Retro Remote Agent' in str(x.get('title')):
                print('    agent console window:', x)
        log = await show_log(ip)
        (HERE / f'wdlive_{step}.log').write_text(log)
        await text(ip, f'DELETE {SWAP}')
        return 0

    if step == 'post':
        for p in named(await procs(ip), 'agentwd_t.exe'):
            print(await text(ip, f'EXEC taskkill /f /pid {p["pid"]}'))
        await asyncio.sleep(2)
        assert not named(await procs(ip), 'agentwd_t.exe'), 'test instance still runs'
        log = await show_log(ip)
        EVID.mkdir(parents=True, exist_ok=True)
        (EVID / 'armed_live_test_124.log').write_text(log)
        for f in (T_EXE, T_LOG, r'C:\WDTEST\retro_agent.exe', SWAP):
            print(f, (await text(ip, f'DELETE {f}'))[:60])
        print(await text(ip, r'EXEC cmd /c rd C:\WDTEST'))
        return 0
    print('unknown step'); return 2


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main(sys.argv[1], sys.argv[2])))
