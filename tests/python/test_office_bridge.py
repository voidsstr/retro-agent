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
    assert '--accept-routes=false' in SRC and '--accept-dns=false' in SRC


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
