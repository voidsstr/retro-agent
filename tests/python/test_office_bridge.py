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


ALIAS = (SCRIPT.parent / 'install-nas-alias.sh').read_text()
RELAY = (SCRIPT.parent / 'share-relay.py').read_text()


def _watcher():
    return ALIAS[ALIAS.index("<<'EOF'"):ALIAS.index('\nEOF\n')]


def test_nas_alias_exists_only_on_the_office_subnet():
    # At home 192.168.1.122 is the REAL NAS: with the alias up, this Mac's own
    # traffic to it would come to itself. Added only for an office en0 address,
    # removed for anything else - including NO address (asleep, roaming).
    w = _watcher()
    assert '192.168.4.*|192.168.5.*|192.168.6.*|192.168.7.*) office=1' in w
    assert '*) office=0' in w
    assert 'ifconfig lo0 -alias "$NAS"' in w and 'netmask 255.255.255.255' in w
    assert 'sleep 2' in w


def test_nas_alias_goes_on_lo0_with_weak_host_only_in_the_office():
    # On en0 tailscaled made the NAS address a local route and the relay's
    # SOCKS dial looped back into itself (measured 2026-12-14). On lo0 a packet
    # from en0 is only delivered with check_interface=0 - set in the office,
    # restored to the recorded value everywhere else.
    w = _watcher()
    assert 'ifconfig lo0 alias "$NAS"' in w and 'ifconfig en0 alias' not in w
    assert 'net.inet.ip.check_interface=0' in w
    assert 'net.inet.ip.check_interface="$want"' in w
    assert '[[ -f "$ORIG" ]] || sysctl -n net.inet.ip.check_interface >"$ORIG"' in ALIAS


def test_root_daemon_runs_a_root_owned_script():
    # A root LaunchDaemon running a user-writable file is a privilege escalation.
    assert 'DIR="/Library/Application Support/RetroFleet"' in ALIAS
    assert 'chown root:wheel "$WATCHER"' in ALIAS
    assert '/usr/local' not in ALIAS


def test_install_removes_the_pf_redirect_it_replaces():
    # The pf rdr was measured not to deliver on this Mac and black-holed its
    # target port - nothing of it may be left loaded.
    assert not (SCRIPT.parent / 'install-pf.sh').exists()
    old = ALIAS[ALIAS.index('remove_old_pf() {'):ALIAS.index('if [[ "${1:-}" == "--remove" ]]')]
    assert 'pfctl -a com.apple/retro-office-share -F all' in old
    assert 'net.inet.ip.forwarding=0' in old
    assert ALIAS.count('remove_old_pf') >= 3   # defined, on install, on --remove


def test_relay_refuses_outsiders_and_works_only_in_the_office():
    assert "ipaddress.ip_address(peer) not in OFFICE" in RELAY
    assert "office_ip() is None" in RELAY            # Mac elsewhere: accept nothing
    keeper = RELAY[RELAY.index('async def route_keeper'):RELAY.index('async def main')]
    assert 'if mac_ip:' in keeper                       # no route pushes off-site


def test_relay_verifies_the_route_it_pushes():
    push = RELAY[RELAY.index('async def push_route'):RELAY.index('async def route_keeper')]
    assert "command_text('EXEC route print'" in push    # post-condition, not the EXEC's OK
    assert "[NAS, '255.255.255.255', mac_ip]" in push


def test_relay_serves_only_connections_made_to_the_nas_address():
    # It listens on the WILDCARD (the only way an unprivileged process binds
    # 445 on macOS), so the destination check is what keeps it from serving
    # this Mac's own addresses.
    assert 'PORTS = {445: 445, 139: 139}' in RELAY
    assert "start_server(serve(nas), '0.0.0.0', lp)" in RELAY
    assert "local = cw.get_extra_info('sockname')[0]" in RELAY
    assert 'local != NAS' in RELAY


def test_status_flags_an_alias_outside_the_office():
    status = SRC[SRC.index('cmd_status() {'):SRC.index('cmd_stop() {')]
    assert 'ALIAS $NAS ON lo0 OUTSIDE THE OFFICE' in status
    assert 'ALIAS $NAS ON en0 - loops the relay into itself' in status
    assert 'lsof -nP -iTCP:445 -sTCP:LISTEN' in status
