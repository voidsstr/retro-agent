#!/usr/bin/env python3
r"""Prove the staged DOOM 3 co-op launcher really joins the fleet co-op server.

WHY A SCRIPT AND NOT A HANDFUL OF AGENT COMMANDS
------------------------------------------------
"Co-op is deployed" is three separate claims and only the last one is worth
anything: the files are on the box, a shortcut exists, and *the game actually
reaches game/mars_city1 with this machine in the server's player list*. The
first two were true on 2026-12-23 on boxes nobody had ever launched it on.

So this drives the end-to-end check, on as many boxes at once as asked, and
decides from the SERVER's own player list - not from a process list, and not
from "the launcher returned". A DOOM3.exe sitting on an error dialog looks
identical to a connected client in PROCLIST.

    python3 scripts/fleet/doom3_coop_join.py 192.168.1.110 192.168.1.171
    python3 scripts/fleet/doom3_coop_join.py --leave 192.168.1.110

The staged launcher passes `+set ui_name %COMPUTERNAME%`, so each box appears
in the server's list under its own name: the server reports NAMES, and two
clients both called "Player" cannot be told apart - exactly the ambiguity that
hid a stuck slot for twelve hours (scripts/game-servers/doom3-coop/README.md).
That is also what this script matches boxes on, so it needs each box's
hostname, which it reads from the agent's greeting.
"""
import argparse, asyncio, os, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "game-servers"))
from client.retro_protocol import RetroConnection          # noqa: E402
from gameservers import probe_idtech4                      # noqa: E402

SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
COOP_PORT = 27667
LAUNCHER = "Play DOOM 3 - Co-op.bat"


async def _conn(ip, timeout=12.0):
    c = RetroConnection(ip, 9898)
    await c.connect(SECRET, timeout=timeout)
    return c


async def _games_dir(c):
    """GamesDir, or C:\\Games. GAMESYNC honours the registry value, so a box
    with a second disk (.243, .186) does not keep its titles on C:."""
    try:
        s, d = await c.send_command("REGREAD HKLM Software\\RetroAgent")
        txt = d.decode("ascii", "replace")
        for line in txt.replace(",", "\n").splitlines():
            if "GamesDir" in line:
                for part in line.split('"'):
                    if len(part) > 2 and part[1] == ":":
                        return part.rstrip("\\")
    except Exception:
        pass
    return "C:\\Games"


async def kill(ip):
    c = await _conn(ip)
    try:
        await c.send_command('EXEC taskkill /f /im "DOOM3.exe"')
    finally:
        await c.close()


async def hostname(ip):
    c = await _conn(ip)
    try:
        return c.hostname
    finally:
        await c.close()


async def launch(ip):
    c = await _conn(ip)
    try:
        gd = await _games_dir(c)
        d3 = "%s\\Doom3" % gd
        await c.send_command('EXEC taskkill /f /im "DOOM3.exe"')
        # The launcher is a .bat, so it must be started through cmd with the
        # working directory set: it resolves FLEETRES and the tree from %~dp0,
        # and DOOM 3 itself dies on "Cannot find 'C:\config.txt'" when started
        # from the wrong cwd.
        cmd = ('EXEC cmd /c cd /d "%s" ^&^& start "" "%s"' % (d3, LAUNCHER))
        s, data = await c.send_command(cmd)
        return data.decode("ascii", "replace").strip()[:200]
    finally:
        await c.close()


async def shot(ip, out_dir, label):
    from PIL import Image
    c = await _conn(ip, timeout=20.0)
    try:
        data = await c.command_binary("SCREENSHOT 0")
    finally:
        await c.close()
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bmp = out_dir / ("%s.bmp" % label)
    bmp.write_bytes(data)
    png = out_dir / ("%s.png" % label)
    Image.open(bmp).save(png, optimize=True)
    bmp.unlink()
    return png


def server_players(host="127.0.0.1"):
    info = probe_idtech4(COOP_PORT, timeout=4.0, host=host)
    if not info:
        return None
    return info


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ips", nargs="+")
    ap.add_argument("--wait", type=int, default=180,
                    help="seconds to wait for every box to appear in the list")
    ap.add_argument("--shots", default=str(ROOT / "docs" / "evidence" / "doom3-coop"))
    ap.add_argument("--leave", action="store_true", help="just close the game")
    args = ap.parse_args()

    if args.leave:
        for ip in args.ips:
            await kill(ip)
            print("%-16s DOOM3.exe killed" % ip)
        return 0

    names = {}
    for ip in args.ips:
        try:
            names[ip] = await hostname(ip)
        except Exception as e:
            print("%-16s UNREACHABLE: %s" % (ip, e))
            return 1
        print("%-16s launching co-op (%s) ... %s"
              % (ip, names[ip], await launch(ip)))

    seen, deadline = {}, time.time() + args.wait
    while time.time() < deadline and len(seen) < len(args.ips):
        await asyncio.sleep(10)
        info = server_players()
        if not info:
            print("  server did not answer getInfo")
            continue
        lst = info.get("player_list")
        if lst is None:
            print("  server answered but the player list did not parse")
            continue
        for p in lst:
            seen.setdefault(p["name"], p)
        print("  map %s, %d player(s): %s" %
              (info.get("map"), len(lst),
               ", ".join("%s ping %d" % (p["name"], p["ping"]) for p in lst) or "-"))

    ok = True
    for ip in args.ips:
        png = await shot(ip, args.shots, "%s-%s" % (ip.split(".")[-1], time.strftime("%m%d-%H%M")))
        joined = names[ip] in seen
        print("%-16s %-14s in the server's player list: %s   screenshot %s"
              % (ip, names[ip] or "?", "YES" if joined else "NO", png))
        if not joined:
            ok = False
    print("players the server reported: %s" % (", ".join(sorted(seen)) or "NONE"))
    if not ok:
        print("NOT PROVEN: a box that is not in the list did not join, whatever "
              "its screenshot shows")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
