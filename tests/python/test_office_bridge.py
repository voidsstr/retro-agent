"""scripts/office-bridge/office-bridge.sh - the Mac that carries an off-site XP
box onto the retro tailnet.

The Mac running it is ALSO logged into a different (work) tailnet through the
Tailscale app. The bridge is only safe because it never talks to that app's
daemon and never exposes more than the named retro boxes, so those are the
invariants pinned here - in both directions.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts' / 'office-bridge' / 'office-bridge.sh'
SRC = SCRIPT.read_text()
CODE = '\n'.join(l for l in SRC.splitlines() if not l.lstrip().startswith('#'))


def test_script_parses():
    subprocess.run(['bash', '-n', str(SCRIPT)], check=True)


def test_every_cli_call_pins_the_bridge_socket():
    # The only place the CLI binary is run without ts() is `install`'s version
    # print, which needs no daemon. Anything else would reach the WORK tailnet.
    assert 'ts()  { "$BIN/tailscale" --socket="$SOCK" "$@"; }' in SRC
    # Text inside an echo is advice to the operator (status tells them to fix
    # the APP with `tailscale set ...`), not a call - strip it before matching.
    calls = [re.sub(r'echo\s+".*"', '', l) for l in CODE.splitlines()]
    bare = [l for l in calls
            if re.search(r'(^|[\s;(])(\$BIN/)?tailscale\s', l)
            and '--socket' not in l and 'version' not in l]
    assert bare == [], bare


def test_daemon_is_userspace_with_its_own_state_socket_and_port():
    m = re.search(r'"\$BIN/tailscaled"(.*?)>>', CODE, re.S)
    assert m, 'tailscaled launch not found'
    launch = m.group(1)
    for flag in ('--tun=userspace-networking', '--statedir=', '--socket="$SOCK"', '--port='):
        assert flag in launch, flag
    port = re.search(r'TS_PORT="\$\{OFFICE_BRIDGE_PORT:-(\d+)\}"', SRC).group(1)
    assert port != '41641', "41641 is the Tailscale app's own port"


def test_only_single_hosts_are_advertised():
    assert 'routes="${routes:+$routes,}$ip/32"' in SRC
    assert '--accept-dns=false' in SRC


def test_bridge_accepts_routes_only_because_it_is_userspace():
    # Accepting the home NAS route is safe for the bridge ONLY because a
    # userspace tailscaled installs no OS routes. If the launch ever loses
    # --tun=userspace-networking, the same flag recreates the LOOP the
    # Tailscale app caused on 2026-12-01.
    assert '--accept-routes=true' in SRC
    for launch in re.findall(r'"\$BIN/tailscaled"(.*?)(?:>>|&\n)', CODE, re.S):
        assert '--tun=userspace-networking' in launch
        assert '--socks5-server="localhost:$SOCKS_PORT"' in launch


def _check(ip):
    return subprocess.run(['bash', str(SCRIPT), 'check-ip', ip],
                          capture_output=True, text=True).returncode


@pytest.mark.parametrize('ip', ['192.168.4.50', '10.0.0.5', '172.16.1.1', '172.31.255.254'])
def test_check_ip_accepts_private_hosts(ip):
    assert _check(ip) == 0


@pytest.mark.parametrize('ip', ['8.8.8.8', '172.32.0.1', '192.168.4.0/22', '192.168.4.0',
                                '192.168.7.255', '192.168.4.256', '100.77.89.19', '', 'xp'])
def test_check_ip_refuses_everything_else(ip):
    assert _check(ip) != 0


@pytest.mark.skipif(shutil.which('caffeinate') is None, reason='macOS only')
def test_caffeinate_follows_the_daemon_pid():
    # caffeinate wrapping the command would leave the pidfile naming caffeinate,
    # and killing it does not stop tailscaled.
    assert 'caffeinate -i -w "$(cat "$PIDF")"' in SRC


def test_login_item_survives_a_logout_and_runs_a_stable_copy():
    # launchd must start it at login and restart it if it dies...
    assert '<key>RunAtLoad</key><true/>' in SRC and '<key>KeepAlive</key><true/>' in SRC
    # ...from a copy in the state dir, never from a git worktree that may be
    # removed or switched to another branch.
    assert '<string>$SVC_SCRIPT</string><string>service</string>' in SRC
    assert 'SVC_SCRIPT="$STATE/office-bridge.sh"' in SRC


def test_login_run_readvertises_what_start_saved():
    # `start` saves the box list BEFORE touching the daemon, and both `start`
    # and the login-time service advertise exactly that list - otherwise a
    # reboot would silently drop (or change) the route home relies on.
    start = SRC[SRC.index('cmd_start() {'):SRC.index('cmd_service() {')]
    assert start.index('>"$BOXES"') < start.index('start_daemon')
    service = SRC[SRC.index('cmd_service() {'):SRC.index('cmd_enable() {')]
    assert 'ts set --advertise-routes="$(saved_routes)"' in start
    assert 'ts set --advertise-routes="$(saved_routes)"' in service


def test_stop_uses_bootout_not_kill_when_launchd_owns_it():
    # KeepAlive restarts a killed daemon within ThrottleInterval, so a `stop`
    # that only kills would be undone 30 s later (checked on the Mac).
    stop = SRC[SRC.index('cmd_stop() {'):]
    assert stop.index('launchctl bootout') < stop.index('kill ')


def test_always_on_service_only_holds_the_mac_awake_on_ac():
    service = SRC[SRC.index('cmd_service() {'):SRC.index('cmd_enable() {')]
    assert 'caffeinate -s -w' in service and 'caffeinate -i' not in service


PF = (SCRIPT.parent / 'install-pf.sh').read_text()
RELAY = (SCRIPT.parent / 'share-relay.py').read_text()


def test_pf_redirect_matches_only_office_sources():
    # At home 192.168.1.122 is the REAL NAS: a rule matching any source would
    # hijack this Mac's own traffic to it. Every rdr must name the office subnet.
    rdr = [l for l in PF.splitlines() if l.lstrip().startswith('rdr ')]
    assert len(rdr) == 2
    for l in rdr:
        assert 'from $OFFICE to $NAS' in l and 'from any' not in l
    assert 'OFFICE=192.168.4.0/22' in PF
    assert '/etc/pf.conf' not in [w for l in PF.splitlines() if not l.startswith('#') for w in l.split()]


def test_relay_refuses_outsiders_and_works_only_in_the_office():
    assert "ipaddress.ip_address(peer) not in OFFICE" in RELAY
    assert "office_ip() is None" in RELAY            # Mac elsewhere: accept nothing
    keeper = RELAY[RELAY.index('async def route_keeper'):RELAY.index('async def main')]
    assert 'if mac_ip:' in keeper                       # no route pushes off-site


def test_relay_verifies_the_route_it_pushes():
    push = RELAY[RELAY.index('async def push_route'):RELAY.index('async def route_keeper')]
    assert "command_text('EXEC route print'" in push    # post-condition, not the EXEC's OK
    assert "[NAS, '255.255.255.255', mac_ip]" in push


def test_relay_ports_match_the_pf_redirect():
    assert 'PORTS = {14450: 445, 11390: 139}' in RELAY
    assert 'port 445 -> (en0) port 14450' in PF and 'port 139 -> (en0) port 11390' in PF
