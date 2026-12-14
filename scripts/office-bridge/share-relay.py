#!/usr/bin/env python3
"""share-relay.py - give an office retro box the home NAS share, through this Mac.

The agent has the share's address compiled in (\\\\192.168.1.122\\files: GAMESYNC,
auto-update, hardware publishing), and the office box sends anything for
192.168.1.x to the office router, which has never heard of it. Three pieces
fix that without touching the agent:

  1. the box gets ONE host route, 192.168.1.122 -> this Mac's office address.
     This relay keeps that route right through the agent, because the Mac's
     address comes from DHCP and moves;
  2. a root watcher (install-nas-alias.sh, sudo, once) holds 192.168.1.122 as
     a lo0 alias (with check_interface=0) while - and only while - the Mac is on
     the office subnet, so the box's SMB packets are addressed to this Mac and
     accepted normally. NOT en0: tailscaled then treats the NAS address as a
     local route and this relay's own SOCKS dial for the NAS loops back here;
  3. this relay listens on *:445 and *:139 and carries each connection through
     the bridge's SOCKS5 port to the tailnet, where a home node advertises
     192.168.1.122/32.

The box still sees the NAS as 192.168.1.122, so nothing on it changes but the
route. Away from the office (this Mac on any other network) the relay serves
nothing and pushes no route, and the alias is gone. A connection is served only
when it was made TO 192.168.1.122 FROM the office subnet: the wildcard listen is
what lets an unprivileged process bind 445 on macOS, not a wish to serve the
Mac's other addresses. (A pf redirect to a high port was tried first and
measured not to work on this Mac - see install-nas-alias.sh.)

Run by office-bridge.sh's launchd service; not meant to be started by hand.
"""
import asyncio
import ipaddress
import logging
import os
import socket
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from retro_protocol import RetroConnection  # copied beside this file by `enable`

NAS = os.environ.get('OFFICE_SHARE_NAS', '192.168.1.122')
OFFICE = ipaddress.ip_network(os.environ.get('OFFICE_SUBNET', '192.168.4.0/22'))
SOCKS = ('127.0.0.1', int(os.environ.get('OFFICE_SOCKS_PORT', '1055')))
# local listen port -> NAS port: the real SMB ports, on the wildcard address
# (macOS lets an unprivileged process bind a port below 1024 only there).
PORTS = {445: 445, 139: 139}
BOXES = os.environ.get('OFFICE_BOXES', os.path.expanduser('~/.retro-fleet/office-bridge/boxes'))
SECRET = 'retro-agent-secret'
ROUTE_CHECK_S = 60

log = logging.getLogger('share-relay')


def office_ip():
    """This Mac's address on the office subnet, or None when it is elsewhere."""
    for ifname in ('en0', 'en1'):
        try:
            ip = subprocess.run(['ipconfig', 'getifaddr', ifname], capture_output=True,
                                text=True, timeout=5).stdout.strip()
        except Exception:
            continue
        if ip and ipaddress.ip_address(ip) in OFFICE:
            return ip
    return None


async def socks5_connect(host, port):
    r, w = await asyncio.open_connection(*SOCKS)
    w.write(b'\x05\x01\x00')                                   # no auth
    await w.drain()
    if await r.readexactly(2) != b'\x05\x00':
        raise ConnectionError('SOCKS5: auth refused')
    w.write(b'\x05\x01\x00\x01' + socket.inet_aton(host) + struct.pack('>H', port))
    await w.drain()
    head = await r.readexactly(4)
    if head[1] != 0:
        raise ConnectionError(f'SOCKS5: connect to {host}:{port} failed, code {head[1]}')
    await r.readexactly({1: 4, 4: 16}.get(head[3], 0) + 2)     # bound addr + port
    return r, w


async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except (ConnectionError, asyncio.IncompleteReadError):
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


def serve(nas_port):
    async def handle(cr, cw):
        peer = cw.get_extra_info('peername')[0]
        local = cw.get_extra_info('sockname')[0]
        # Only connections made TO the NAS address (the office alias - never
        # this Mac's own addresses), from office machines, while in the office.
        if (local != NAS or office_ip() is None
                or ipaddress.ip_address(peer) not in OFFICE):
            log.warning('refused %s -> %s (only %s from %s, with the Mac in the office)',
                        peer, local, NAS, OFFICE)
            cw.close()
            return
        try:
            nr, nw = await asyncio.wait_for(socks5_connect(NAS, nas_port), 20)
        except Exception as e:
            log.error('%s -> %s:%d NOT reachable through the tailnet: %s '
                      '(is %s/32 advertised by a home node and approved?)', peer, NAS, nas_port, e, NAS)
            cw.close()
            return
        log.info('%s -> %s:%d via tailnet', peer, NAS, nas_port)
        await asyncio.gather(pipe(cr, nw), pipe(nr, cw))
    return handle


async def push_route(box, mac_ip):
    """Point the box's host route for the NAS at this Mac, then READ IT BACK."""
    c = RetroConnection(box, 9898)
    try:
        await c.connect(SECRET, timeout=15.0)
        await c.command_text(f'EXEC cmd /c route delete {NAS} >nul 2>&1 & '
                             f'route -p add {NAS} mask 255.255.255.255 {mac_ip}', timeout=30)
        table = await c.command_text('EXEC route print', timeout=30)
    finally:
        await c.close()
    ok = any(l.split()[:3] == [NAS, '255.255.255.255', mac_ip] for l in table.splitlines())
    if ok:
        log.info('%s: route %s -> %s set and verified', box, NAS, mac_ip)
    else:
        log.error('%s: route %s -> %s NOT present after setting it', box, NAS, mac_ip)
    return ok


async def route_keeper():
    done = {}                                  # box -> mac_ip it was verified with
    while True:
        mac_ip = office_ip()
        if mac_ip:
            try:
                boxes = [l.strip() for l in open(BOXES) if l.strip()]
            except OSError:
                boxes = []
            for box in boxes:
                if done.get(box) == mac_ip:
                    continue
                try:
                    if await push_route(box, mac_ip):
                        done[box] = mac_ip
                except Exception as e:             # box off / agent down: retry next pass
                    log.info('%s: agent not reachable yet (%s); will retry', box, e)
        await asyncio.sleep(ROUTE_CHECK_S)


async def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s share-relay %(levelname)s %(message)s')
    servers = [await asyncio.start_server(serve(nas), '0.0.0.0', lp) for lp, nas in PORTS.items()]
    log.info('listening %s -> %s via SOCKS %s:%d; office subnet %s; Mac office IP now %s',
             ', '.join(f'{lp}->{nas}' for lp, nas in PORTS.items()), NAS, *SOCKS, OFFICE, office_ip())
    async with asyncio.TaskGroup() as tg:
        for s in servers:
            tg.create_task(s.serve_forever())
        tg.create_task(route_keeper())


if __name__ == '__main__':
    asyncio.run(main())
