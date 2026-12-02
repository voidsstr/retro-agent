"""Hosts outside 192.168.1.0/24: the chat daemon claims an off-site box by address.

The office ML350 (NSC-C575328353D, 192.168.4.138) reaches the retro tailnet
only through the operator's Mac (Tailscale node office-bridge, advertising a
/32 route), and only while the operator is in the office - offline is its
NORMAL state (docs/machines/192.168.4.138-NSC-C575328353D.md). The daemon
swept only 192.168.1.1-254 and heard only UDP broadcasts, which never cross a
subnet route, so it could never claim that box (2026-12-02). Now:

  * ~/.retro-fleet/extra-hosts.txt (path: RETRO_CHAT_EXTRA_HOSTS_FILE) plus
    RETRO_CHAT_EXTRA_HOSTS list extra hosts: IPv4 literals only, one warning
    per bad entry, never a crash, re-read when the file changes;
  * every sweep starts ONE background probe per unclaimed extra host (a 12 s
    timeout; none while one is in flight), outside the /24 gather - so a
    refusing or hung extra host neither delays a LAN claim nor fools the
    "the network is down" guard (next_discovery_delay); a CLAIMED one does
    not slow the LAN rescan either, and its wait/send connections get the
    probe's long timeout;
  * an absent extra host is just unclaimed: nothing logged per sweep, no
    warning, no error, no backoff; a claimed one that drops is released like
    a powered-off fleet box, and --status follows;
  * a box whose PROXY_GET owner is any of this host's own addresses (its
    tailnet 100.x) is ours; one owned by another host is still skipped;
  * --status lists the extra hosts and which are claimed.

The module skips only against an nsc-assistant checkout whose git history
never had the feature (predates_extra_hosts); after that a daemon without it
FAILS these tests.

Every connection goes to a fake agent on localhost (chat_fake_agent.py), the
/24 sweep is answered by a stub that never touches the network, and the extra
hosts probed here are RFC 5737 documentation addresses - nothing can reach a
real box, even by mistake. 192.168.4.138 itself is only ever parsed.

Run: NSC_ASSISTANT_DIR=<nsc worktree> pytest tests/python/test_chat_daemon_extra_hosts.py
"""

import asyncio
import importlib.util
import ipaddress
import json
import logging
import os
import subprocess
import sys
import time
import warnings
from types import SimpleNamespace

import pytest

from chat_fake_agent import DAEMON, NSC, FakeAgent, load_daemon, point_at, wait_until

# The operator-facing name the feature introduced: the env var, which also
# names the file override (RETRO_CHAT_EXTRA_HOSTS_FILE).
FEATURE = "RETRO_CHAT_EXTRA_HOSTS"


def predates_extra_hosts(daemon=DAEMON, checkout=NSC):
    """The reason to SKIP this module against `daemon`, or None to RUN it.

    Only a daemon whose checkout's git HISTORY never contained the feature is
    skipped - an nsc-assistant checkout older than it. Once a commit that
    added FEATURE is an ancestor of the checked-out HEAD, a daemon file
    without it is a regression (a rename, an inlined helper, a merge that
    dropped the hunk) and every test here must run and FAIL. A check on the
    file alone turned all of them into skips in exactly that case while
    run_all.sh stayed green. When git cannot answer, the tests run."""
    try:
        if FEATURE in daemon.read_text(errors="replace"):
            return None
        rel = daemon.resolve().relative_to(checkout.resolve()).as_posix()
        added = subprocess.run(
            ["git", "-C", str(checkout), "log", "--format=%h", "-S", FEATURE, "--", rel],
            capture_output=True, text=True, timeout=60, check=True).stdout.split()
    except Exception:
        return None
    if added:
        return None
    return (f"SKIPPED: the chat daemon at {daemon} predates extra hosts (no commit in "
            f"its history ever added {FEATURE}) - the off-site-box tests did NOT run; "
            f"point NSC_ASSISTANT_DIR at an nsc-assistant checkout that has them")


_PREDATES = predates_extra_hosts() if DAEMON.is_file() else None
if _PREDATES:
    warnings.warn(_PREDATES)            # shows in the default -q summary, unlike a skip reason

pytestmark = [
    pytest.mark.skipif(not DAEMON.is_file(),
                       reason=f"chat daemon not checked out at {DAEMON}"),
    pytest.mark.skipif(bool(_PREDATES), reason=_PREDATES or ""),
]

X, Y = "198.51.100.7", "203.0.113.9"      # extra hosts (RFC 5737: never routed)
LAN = "192.168.1.211"
OFFICE = "192.168.4.138"                   # parsed only, never connected to
TAILNET_ME = "100.65.2.71"                 # the dev host's tailnet address


def run(coro, timeout=30):
    return asyncio.run(asyncio.wait_for(coro, timeout))


def make(tmp_path, file_text=None, env=""):
    """A daemon whose extra-hosts file (under tmp_path) holds `file_text`."""
    mod = load_daemon(tmp_path)
    if file_text is not None:
        mod.EXTRA_HOSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        mod.EXTRA_HOSTS_FILE.write_text(file_text)
    mod.EXTRA_HOSTS_FROM_ENV = env
    return mod


def route(mod, agents):
    """Connections to each fake IP reach its fake agent; every other address
    (the whole /24 sweep) answers nothing, without touching the network.
    Returns the (ip, timeout) of every probe made."""
    point_at(mod, agents)
    real = mod.try_connect
    probes = []

    async def try_connect(ip, timeout=8.0):
        probes.append((ip, timeout))
        if ip in agents:
            return await real(ip, timeout=timeout)
        return None

    mod.try_connect = try_connect
    return probes


async def _silent_server():
    """Accepts and never answers: a box - or a bridge - that has hung."""
    async def handler(reader, writer):
        try:
            await reader.read()          # until the client's FIN; never a reply
        except Exception:
            pass
        finally:
            writer.close()
    srv = await asyncio.start_server(handler, "127.0.0.1", 0)
    return srv, srv.sockets[0].getsockname()[1]


def _daemon_msgs(caplog, level=logging.DEBUG):
    return [r.getMessage() for r in caplog.records
            if r.name == "retro_chat_daemon" and r.levelno >= level]


# --- the list --------------------------------------------------------------

def test_the_list_takes_comments_blank_lines_and_duplicates(tmp_path):
    mod = load_daemon(tmp_path)
    text = ("# office ML350 behind the office-bridge Mac\n"
            "\n"
            f"{OFFICE}   # NSC-C575328353D\n"
            f"   {X}\n"
            f"{OFFICE}\n"                         # a duplicate is probed once
            f"{Y}, 192.168.1.50\n")               # commas and blanks also separate
    hosts, problems = mod.parse_extra_hosts(text, "extra-hosts.txt")
    assert hosts == [OFFICE, X, Y, "192.168.1.50"]
    assert problems == []


def test_a_file_saved_by_a_windows_editor_still_parses(tmp_path, caplog):
    """A UTF-8 BOM would otherwise glue itself to the first address and turn
    it into a 'name'; CRLF line ends are just line ends."""
    caplog.set_level(logging.INFO)
    mod = make(tmp_path)
    mod.EXTRA_HOSTS_FILE.write_bytes(b"\xef\xbb\xbf" + f"{X}\r\n# office\r\n{Y}\r\n".encode())
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == (X, Y)
    assert not _daemon_msgs(caplog, logging.WARNING)


BAD = {
    "office-xp": "names are not accepted",
    "192.168.4.0/24": "a network",
    "::1": "IPv6",
    "fe80::1": "IPv6",
    "[2001:db8::1]": "IPv6",
    "192.168.004.138": "not a valid IPv4",    # leading zeros: a 2nd key for one box
    "256.1.1.1": "not a valid IPv4",
    "1.2.3": "not a valid IPv4",
    "0.0.0.0": "not a host address",
    "255.255.255.255": "not a host address",
    "224.0.0.1": "not a host address",
}


def test_every_bad_entry_is_ignored_with_one_warning_and_never_crashes(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    mod = make(tmp_path, "\n".join([X, *BAD, Y]) + "\n")
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == (X, Y), "the good entries around the bad ones survive"
    warnings = _daemon_msgs(caplog, logging.WARNING)
    assert len(warnings) == len(BAD), warnings
    for token, why in BAD.items():
        hits = [w for w in warnings if repr(token) in w]
        assert len(hits) == 1 and why in hits[0], (token, warnings)
    assert f"{mod.EXTRA_HOSTS_FILE}:2" in warnings[0], "say where the bad entry is"
    assert not _daemon_msgs(caplog, logging.ERROR)


def test_the_env_list_adds_to_the_file_and_a_duplicate_is_probed_once(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    mod = make(tmp_path, f"{X}\n{OFFICE}\n", env=f"{Y}, {X}  192.168.1.50,,bogus")
    mod.refresh_extra_hosts()
    assert mod._extra_hosts == (X, OFFICE, Y, "192.168.1.50")
    lan, extra = mod.discovery_targets()
    assert extra == [X, OFFICE, Y], "an address inside the /24 is left to the sweep"
    assert len(lan) == 254 and lan.count("192.168.1.50") == 1
    assert [w for w in _daemon_msgs(caplog, logging.WARNING)
            if "'bogus'" in w and "RETRO_CHAT_EXTRA_HOSTS" in w]
    # the env alone works too
    only_env = make(tmp_path / "env", env=Y)
    only_env.refresh_extra_hosts()
    assert only_env._extra_hosts == (Y,)


def test_a_missing_file_is_no_extra_hosts_and_says_nothing(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    mod = make(tmp_path)                           # no file, no env
    assert not mod.EXTRA_HOSTS_FILE.exists()
    assert mod.refresh_extra_hosts() is False
    assert mod._extra_hosts == () and mod.discovery_targets()[1] == []
    assert _daemon_msgs(caplog) == []


def test_the_file_is_reread_when_it_changes_and_only_then(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    mod = make(tmp_path, f"{X}\nnot-an-ip\n")
    f = mod.EXTRA_HOSTS_FILE
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == (X,)
    first = _daemon_msgs(caplog)
    assert sum("extra hosts to probe" in m for m in first) == 1, "the startup line"
    assert sum("'not-an-ip'" in m for m in first) == 1
    # unchanged: one stat per sweep, no read, nothing said - however many sweeps
    for _ in range(5):
        assert mod.refresh_extra_hosts() is False
    assert _daemon_msgs(caplog) == first
    # a host is added while the daemon runs: picked up with no restart
    f.write_text(f"{X}\n{Y}\n")
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == (X, Y)
    added = _daemon_msgs(caplog)[len(first):]
    assert len(added) == 1 and Y in added[0] and "was" in added[0], added
    # a same-size edit is still seen (mtime moves)
    st = f.stat()
    z = "203.0.113.8"                              # same length as Y
    f.write_text(f"{X}\n{z}\n")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert f.stat().st_size == st.st_size
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == (X, z)
    # the file is removed: no extra hosts, said once, nothing about the file
    before = len(_daemon_msgs(caplog))
    f.unlink()
    assert mod.refresh_extra_hosts() is True
    assert mod._extra_hosts == ()
    assert _daemon_msgs(caplog)[before:] == [f"extra hosts: none now (was {[X, z]})"]
    assert mod.refresh_extra_hosts() is False


_fresh_seq = iter(range(1, 1_000_000))


def fresh_daemon(monkeypatch, **env):
    """The daemon imported as the service imports it: its list's file and env
    value taken from the environment at import, with none of load_daemon()'s
    overrides (env value None = unset). Importing reads no file."""
    for key, value in env.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    saved = list(sys.path)
    spec = importlib.util.spec_from_file_location(
        f"retro_chat_daemon_env{next(_fresh_seq)}", DAEMON)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved                        # as load_daemon(): keep `scripts` ours
    return mod


def test_the_documented_names_and_default_path_reach_the_daemon(tmp_path, monkeypatch):
    """The names an operator puts in a unit drop-in - RETRO_CHAT_EXTRA_HOSTS_FILE
    and RETRO_CHAT_EXTRA_HOSTS - and the default ~/.retro-fleet/extra-hosts.txt.
    load_daemon() replaces both values after import, so nothing else pins them:
    a misspelt key would read the default file instead, a missing file is
    deliberately silent, and the box would never be probed with nothing in
    the log or --status to say why."""
    home = tmp_path / "home"
    mod = fresh_daemon(monkeypatch, HOME=str(home), RETRO_FLEET_STATE=None,
                       RETRO_CHAT_EXTRA_HOSTS_FILE=None, RETRO_CHAT_EXTRA_HOSTS=None)
    assert mod.EXTRA_HOSTS_FILE == home / ".retro-fleet" / "extra-hosts.txt"
    assert mod.EXTRA_HOSTS_FROM_ENV == ""
    # beside the durable task queue, wherever RETRO_FLEET_STATE puts it
    mod = fresh_daemon(monkeypatch, RETRO_FLEET_STATE=str(tmp_path / "fs"),
                       RETRO_CHAT_EXTRA_HOSTS=f"{Y}, {OFFICE}")
    assert mod.EXTRA_HOSTS_FILE == tmp_path / "fs" / "extra-hosts.txt"
    assert mod.EXTRA_HOSTS_FROM_ENV == f"{Y}, {OFFICE}"
    # an explicit file wins; the env list is added to it
    own = tmp_path / "elsewhere.txt"
    own.write_text(f"{X}\n")
    mod = fresh_daemon(monkeypatch, RETRO_CHAT_EXTRA_HOSTS_FILE=str(own))
    assert mod.EXTRA_HOSTS_FILE == own
    assert mod.read_extra_hosts() == ([X, Y, OFFICE], [])


def test_an_unreadable_file_is_one_warning_and_discovery_carries_on(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    mod = make(tmp_path, env=Y)
    mod.EXTRA_HOSTS_FILE.mkdir(parents=True)       # a directory where the file goes
    assert mod.refresh_extra_hosts() is True       # the env's host still counts
    assert mod._extra_hosts == (Y,)
    warnings = _daemon_msgs(caplog, logging.WARNING)
    assert len(warnings) == 1 and "cannot read" in warnings[0], warnings
    assert mod.refresh_extra_hosts() is False      # not repeated every sweep
    assert len(_daemon_msgs(caplog, logging.WARNING)) == 1


# --- discovery -------------------------------------------------------------

def test_discovery_targets_add_the_unclaimed_extra_hosts(tmp_path):
    mod = make(tmp_path, f"{X}\n{Y}\n192.168.1.50\n")
    mod.refresh_extra_hosts()
    lan, extra = mod.discovery_targets(exclude={Y, LAN})
    assert extra == [X], "a claimed extra host is not probed again"
    assert LAN not in lan and len(lan) == 253 and lan.count("192.168.1.50") == 1


def test_a_sweep_probes_every_unclaimed_extra_host_with_a_long_timeout(tmp_path):
    async def go():
        mod = make(tmp_path, f"{X}\n{Y}\n")
        mod.refresh_extra_hosts()
        probes = []

        async def fake_probe(ip, timeout=8.0):
            probes.append((ip, timeout))
            return None

        mod.try_connect = fake_probe
        assert await mod.discover_agents(exclude={Y}) == []
        await asyncio.gather(*list(mod._probing.values()))
        return mod, probes

    mod, probes = run(go())
    by_ip = dict(probes)
    assert by_ip[X] == mod.EXTRA_PROBE_TIMEOUT_S and mod.EXTRA_PROBE_TIMEOUT_S >= 8
    assert Y not in by_ip, "a claimed extra host was probed"
    lan = {ip: t for ip, t in probes if ip.startswith("192.168.1.")}
    assert len(lan) == 254 and set(lan.values()) == {8.0}


def test_a_hung_extra_host_delays_neither_the_sweep_nor_a_lan_claim(tmp_path):
    async def go():
        mod = make(tmp_path, f"{X}\n")
        mod.refresh_extra_hosts()
        calls = []

        async def fake_probe(ip, timeout=8.0):
            calls.append(ip)
            if ip == X:
                await asyncio.sleep(3600)          # the Mac sleeps: nothing ever answers
            return ip if ip == LAN else None

        mod.try_connect = fake_probe
        t0 = time.monotonic()
        found = await mod.discover_agents()
        took = time.monotonic() - t0
        assert found == [LAN] and took < 1.0, (found, took)
        assert X in mod._probing, "the extra host's probe is still running"
        await mod.discover_agents(exclude={LAN})
        await mod.discover_agents(exclude={LAN})
        assert calls.count(X) == 1, "a second probe started while the first hung"
        await mod.shutdown()
        assert not mod._probing, "shutdown leaves no probe behind"

    run(go())


def test_the_fast_scan_guard_judges_the_lan_sweep_alone(tmp_path):
    """next_discovery_delay() reads a sub-second sweep as "the network is not
    up". An extra host must not move that reading either way."""
    async def first_sweep_time(mod, lan_s, extra):
        seen = []

        async def fake_probe(ip, timeout=8.0):
            if ip == X:
                if extra == "hung":
                    await asyncio.sleep(3600)
                return None                        # "refused": the bridge answers at once
            await asyncio.sleep(lan_s)
            return None

        mod.try_connect = fake_probe
        mod.next_discovery_delay = lambda n, elapsed: seen.append(elapsed) or 3600
        task = asyncio.create_task(mod.discovery_loop())
        assert await wait_until(lambda: seen, 10)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await mod.shutdown()
        return seen[0]

    async def go():
        up_mod = make(tmp_path / "up", f"{X}\n")
        real = up_mod.next_discovery_delay
        up_mod.DISCOVERY_SUSPICIOUS_S = 0.3
        up = await first_sweep_time(up_mod, 0.5, "refused")
        down_mod = make(tmp_path / "down", f"{X}\n")
        down_mod.DISCOVERY_SUSPICIOUS_S = 0.3
        down = await first_sweep_time(down_mod, 0.0, "hung")
        return up_mod, real, up, down

    mod, real, up, down = run(go())
    # a normal LAN sweep with the bridge refusing in ~0 s: the network is up
    assert 0.5 <= up < 2.0, up
    assert real(1, up) == mod.DISCOVERY_SLOW_S
    # a dead LAN with a hung extra host: still read as down, not as a long sweep
    assert down < 0.3, down
    assert real(1, down) == mod.DISCOVERY_FAST_S


def test_a_claimed_extra_host_does_not_slow_the_lan_rescan(tmp_path):
    """The /24 is rescanned every DISCOVERY_FAST_S (15 s) while nothing is
    claimed and every DISCOVERY_SLOW_S (60 s) once something is. Only a box ON
    THE /24 counts: with the office box claimed and every LAN box off - the
    fleet's resting state - the sweep is still the fallback that claims a box
    whose broadcast never arrives, so it must stay at 15 s. (It counted every
    claimed host, so a claimed office box alone dropped the LAN rescan to
    60 s.) A claimed LAN box still slows it, and a host taken off the list
    while claimed - it stays claimed until it drops - is no LAN box either."""
    async def go(lan_box):
        mod = make(tmp_path / ("lan" if lan_box else "off"), f"{X}\n")
        mod.DISCOVERY_SUSPICIOUS_S = 0.2
        agents = {X: await FakeAgent(poll_ms=100).start()}
        if lan_box:
            agents[LAN] = await FakeAgent(poll_ms=100).start()
        point_at(mod, agents)
        real_probe, real_delay, decisions = mod.try_connect, mod.next_discovery_delay, []

        async def probe(ip, timeout=8.0):
            if ip == X:
                return await real_probe(ip, timeout=timeout)
            await asyncio.sleep(0.3)               # a real /24 sweep: not "suspiciously fast"
            return await real_probe(ip, timeout=timeout) if ip in agents else None

        def delay(n, elapsed):
            decisions.append((frozenset(mod.hosts), mod._extra_hosts, n, real_delay(n, elapsed)))
            return 0.05

        mod.try_connect, mod.next_discovery_delay = probe, delay
        loop = asyncio.create_task(mod.discovery_loop())
        want = frozenset(agents)
        assert await wait_until(lambda: sum(d[0] == want for d in decisions) >= 2, 10)
        if not lan_box:
            mod.EXTRA_HOSTS_FILE.write_text("# the office box is off the list\n")
            assert await wait_until(
                lambda: any(d[0] == want and d[1] == () for d in decisions), 10)
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
        await mod.shutdown()
        for agent in agents.values():
            await agent.stop()
        return mod, [d[1:] for d in decisions if d[0] == want]

    mod, only_x = run(go(lan_box=False))
    assert only_x and all(n == 0 and chose == mod.DISCOVERY_FAST_S
                          for _, n, chose in only_x), only_x
    assert any(listed == () for listed, _, _ in only_x), "the off-the-list case never ran"
    mod, with_lan = run(go(lan_box=True))
    assert with_lan and all(n == 1 and chose == mod.DISCOVERY_SLOW_S
                            for _, n, chose in with_lan), with_lan


def _quiet_start(mod):
    mod.listen_announcements = lambda: asyncio.sleep(0)    # never bind the real UDP 9899
    mod.local_ipv4_addresses = lambda: {mod.ME}
    mod.next_discovery_delay = lambda n, elapsed: 0.05


def record_connects(mod):
    """(ip, timeout) of every connection the daemon opens: probe, wait, send."""
    seen, new_conn = [], mod._new_conn

    def wrapped(ip):
        c = new_conn(ip)
        real = c.connect

        async def connect(secret, timeout=10.0):
            seen.append((ip, timeout))
            return await real(secret, timeout=timeout)

        c.connect = connect
        return c

    mod._new_conn = wrapped
    return seen


def test_an_extra_host_is_claimed_through_the_fake_agent_at_its_ip(tmp_path, caplog):
    caplog.set_level(logging.INFO)

    async def go():
        mod = make(tmp_path, f"# the office box\n{X}\n")
        agent = await FakeAgent(poll_ms=100).start()
        probes = route(mod, {X: agent})
        connects = record_connects(mod)
        _quiet_start(mod)
        main = asyncio.create_task(mod.main_async(install_signals=False))
        assert await wait_until(lambda: X in mod.hosts, 5)
        assert await wait_until(lambda: len(agent.open_conns()) == 2, 5), \
            "an extra host gets the wait + send connections of any claimed box"
        state = json.loads(mod._state_path().read_text())
        assert state["claimed"] == [X] and state["extra_hosts"] == [X]
        assert (X, mod.EXTRA_PROBE_TIMEOUT_S) in probes
        # The wait and send connections get the probe's long timeout too: a
        # path slow enough to need it would otherwise be claimed by the probe
        # and then fail every reconnect (they used a fixed 10 s).
        assert len(connects) >= 3 and {ip for ip, _ in connects} == {X}, connects
        assert all(t >= mod.EXTRA_PROBE_TIMEOUT_S for _, t in connects), connects
        assert mod.connect_timeout(LAN) == mod.CONNECT_TIMEOUT_S == 10, "LAN boxes unchanged"
        mod.request_stop()
        await asyncio.wait_for(main, 10)
        await agent.stop()
        assert all(c["end"] == "eof" for c in agent.conns)

    run(go())
    msgs = _daemon_msgs(caplog)
    assert f"new agent online: {X} (extra host)" in msgs
    assert any("extra hosts to probe" in m and X in m for m in msgs), "the startup line"
    assert not _daemon_msgs(caplog, logging.WARNING)


def test_a_host_added_to_the_file_while_running_is_claimed_without_a_restart(tmp_path):
    async def go():
        mod = make(tmp_path, "# nothing yet\n")
        agent = await FakeAgent(poll_ms=100).start()
        route(mod, {X: agent})
        mod.next_discovery_delay = lambda n, elapsed: 0.05
        loop = asyncio.create_task(mod.discovery_loop())
        await asyncio.sleep(0.3)
        assert X not in mod.hosts
        mod.EXTRA_HOSTS_FILE.write_text(f"# the office box\n{X}\n")
        assert await wait_until(lambda: X in mod.hosts, 5)
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
        await mod.shutdown()
        await agent.stop()

    run(go())


def test_an_absent_extra_host_is_unclaimed_retried_every_sweep_and_silent(tmp_path, caplog):
    caplog.set_level(logging.INFO)

    async def go():
        mod = make(tmp_path, f"{X}\n{Y}\n")
        mod.EXTRA_PROBE_TIMEOUT_S = 0.3
        hung, hung_port = await _silent_server()   # Y: the Mac's netstack accepts, then nothing
        refused = await FakeAgent().start()
        await refused.stop()                       # X: the bridge is up, the box is not
        probes = route(mod, {X: refused, Y: SimpleNamespace(port=hung_port)})
        inner, inflight, peak = mod.try_connect, {X: 0, Y: 0}, {X: 0, Y: 0}

        async def counting(ip, timeout=8.0):
            if ip in inflight:
                inflight[ip] += 1
                peak[ip] = max(peak[ip], inflight[ip])
            try:
                return await inner(ip, timeout=timeout)
            finally:
                if ip in inflight:
                    inflight[ip] -= 1

        mod.try_connect = counting
        mod.next_discovery_delay = lambda n, elapsed: 0.05
        loop = asyncio.create_task(mod.discovery_loop())
        await asyncio.sleep(1.5)
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
        state = json.loads(mod._state_path().read_text())
        await mod.shutdown()
        hung.close()
        await hung.wait_closed()
        return mod, probes, peak, state

    mod, probes, peak, state = run(go())
    n_x = sum(1 for ip, _ in probes if ip == X)
    n_y = sum(1 for ip, _ in probes if ip == Y)
    assert n_x >= 5 and peak[X] == 1, "a refusing extra host is retried on every sweep"
    assert 2 <= n_y <= 6 and peak[Y] == 1, \
        "a hung extra host: one probe at a time, the next once it has timed out"
    assert X not in mod.hosts and Y not in mod.hosts
    assert state["claimed"] == [] and state["extra_hosts"] == [X, Y]
    noisy = _daemon_msgs(caplog, logging.WARNING)
    assert not noisy, noisy
    # Silent means no INFO line per sweep either. setup_logging() logs INFO,
    # and with nothing claimed - most of the time - a sweep runs every 15 s:
    # one line per failed probe is ~5,760 lines a day per absent office box.
    info = _daemon_msgs(caplog, logging.INFO)
    per_sweep = [m for m in info if (X in m or Y in m) and "extra hosts to probe" not in m]
    assert not per_sweep, per_sweep
    repeated = sorted({m for m in info if info.count(m) > 1})
    assert not repeated, f"{n_x} sweeps logged these more than once: {repeated}"


def test_a_claimed_extra_host_that_drops_is_released_quietly_and_reclaimed(tmp_path, caplog):
    caplog.set_level(logging.INFO)

    async def go():
        mod = make(tmp_path, f"{X}\n")
        mod.REAP_IDLE_S = 0.6
        agent = await FakeAgent(poll_ms=100).start()
        route(mod, {X: agent})
        mod.next_discovery_delay = lambda n, elapsed: 0.05
        loop = asyncio.create_task(mod.discovery_loop())
        assert await wait_until(lambda: X in mod.hosts, 5)
        assert await wait_until(lambda: len(agent.open_conns()) == 2, 5)
        await agent.set_up(False)                  # the Mac went to sleep
        assert await wait_until(lambda: X not in mod.hosts, 5)
        await asyncio.sleep(0.5)                   # several sweeps while it is away
        assert X not in mod.hosts
        # --status follows the release: a box that is gone must not go on
        # reading "claimed" until something else happens to republish
        assert json.loads(mod._state_path().read_text())["claimed"] == []
        away = mod.status_discovery_lines(os.getpid())
        assert "claimed: 0 agent(s)" in away, away
        assert any(l.strip().startswith(X) and "not claimed" in l for l in away), away
        await agent.set_up(True)                   # back in the office
        assert await wait_until(lambda: X in mod.hosts, 5)
        assert json.loads(mod._state_path().read_text())["claimed"] == [X]
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
        await mod.shutdown()
        await agent.stop()

    run(go())
    mine = [r for r in caplog.records
            if r.name == "retro_chat_daemon" and X in r.getMessage()]
    assert not [r.getMessage() for r in mine if r.levelno >= logging.WARNING]
    lost = [r for r in mine if "wait conn lost" in r.getMessage()]
    released = [r for r in mine if "releasing it" in r.getMessage()]
    online = [r for r in mine if "new agent online" in r.getMessage()]
    assert len(lost) == 1 and lost[0].levelno == logging.INFO, "one info line, not a warning"
    assert len(released) == 1 and len(online) == 2


def test_an_announcement_from_an_extra_host_is_accepted(tmp_path):
    async def go():
        mod = make(tmp_path, f"{X}\n")
        mod.refresh_extra_hosts()
        agent = await FakeAgent(poll_ms=100).start()
        point_at(mod, {X: agent})
        stranger = "198.51.100.99"                 # outside the /24 and not listed
        mod._on_announcement(stranger)
        assert stranger not in mod._probing and stranger not in mod.hosts
        mod._on_announcement(X)
        assert await wait_until(lambda: X in mod.hosts, 3)
        await mod.shutdown()
        await agent.stop()

    run(go())


# --- ownership: PROXY_GET ---------------------------------------------------

@pytest.mark.parametrize("owner,ours", [
    ("", True),                 # nobody's: anyone may claim it
    ("192.168.1.132", True),    # ME
    (TAILNET_ME, True),         # this host's tailnet address: how an off-site box knows it
    ("192.168.1.249", False),   # another real daemon's host (whitebeast) ...
    ("100.77.89.19", False),    # ... and its tailnet address
])
def test_an_owner_that_is_any_of_this_hosts_addresses_is_us(tmp_path, caplog, owner, ours):
    caplog.set_level(logging.INFO)

    async def go():
        mod = load_daemon(tmp_path)
        mod.local_ipv4_addresses = lambda: {mod.ME, TAILNET_ME}   # this host, read at startup
        mod._set_my_addresses(mod.local_ipv4_addresses())
        agent = await FakeAgent(owner=owner).start()
        point_at(mod, {X: agent})
        got = await mod.try_connect(X, timeout=2)
        await agent.stop()
        return got

    assert (run(go()) == X) is ours
    owned = [m for m in _daemon_msgs(caplog) if "owned by" in m]
    assert owned == ([] if ours else [f"[{X}] owned by {owner}, skipping"])


def test_an_address_that_appears_after_startup_is_picked_up(tmp_path, caplog):
    """A user unit has no network-online.target, so the daemon can start
    before tailscale0 has its address. Knowing only ME, a box set to the
    tailnet address was skipped as somebody else's (the pre-fix behaviour,
    and what a startup-only read would keep doing until a restart). An owner
    that is not one of ours triggers a re-read - at most once a minute."""
    caplog.set_level(logging.INFO)

    async def go():
        mod = load_daemon(tmp_path)
        assert mod._my_addresses == frozenset({mod.ME})
        current, reads = {mod.ME}, []              # tailscale0 has no address yet

        def addresses():
            reads.append(1)
            return set(current)

        mod.local_ipv4_addresses = addresses
        agent = await FakeAgent(owner=TAILNET_ME).start()
        point_at(mod, {X: agent})
        assert await mod.try_connect(X, timeout=2) is None, "re-read: not ours yet"
        current.add(TAILNET_ME)                    # tailscale0 comes up
        assert await mod.try_connect(X, timeout=2) is None, "no second read within a minute"
        mod._my_addresses_read_at -= mod.OWNER_ALIAS_REFRESH_S
        assert await mod.try_connect(X, timeout=2) == X
        await agent.stop()
        return mod, reads

    mod, reads = run(go())
    assert len(reads) == 2 and TAILNET_ME in mod._my_addresses
    assert any("addresses changed" in m and TAILNET_ME in m for m in _daemon_msgs(caplog))


IP_ADDR = (
    "1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever preferred_lft forever\n"
    "2: enp129s0    inet 192.168.1.132/24 brd 192.168.1.255 scope global noprefixroute "
    "enp129s0\\       valid_lft forever preferred_lft forever\n"
    "2: enp129s0    inet 192.168.1.196/24 brd 192.168.1.255 scope global secondary dynamic "
    "noprefixroute enp129s0\\       valid_lft 80000sec preferred_lft 80000sec\n"
    "4: tailscale0    inet 100.65.2.71/32 scope global tailscale0\\       valid_lft forever "
    "preferred_lft forever\n"
    "10: docker0    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0\\       "
    "valid_lft forever preferred_lft forever\n"
    "12: eth9    inet 169.254.10.20/16 brd 169.254.255.255 scope link eth9\\       "
    "valid_lft forever preferred_lft forever\n"
)


def test_this_hosts_addresses_come_from_ip_addr_and_fall_back_to_me(tmp_path, monkeypatch):
    mod = load_daemon(tmp_path)
    assert mod._parse_ip_addr(IP_ADDR) == {"127.0.0.1", "192.168.1.132", "192.168.1.196",
                                           TAILNET_ME, "172.17.0.1", "169.254.10.20"}
    monkeypatch.setattr(mod, "_ipv4s_from_ip_command", lambda: mod._parse_ip_addr(IP_ADDR))
    assert mod.local_ipv4_addresses() == {"192.168.1.132", "192.168.1.196", TAILNET_ME,
                                          "172.17.0.1"}, "no loopback, no link-local"

    def no_iproute2():
        raise FileNotFoundError("ip")

    monkeypatch.setattr(mod, "_ipv4s_from_ip_command", no_iproute2)
    monkeypatch.setattr(mod, "_ipv4s_from_ioctl", lambda: {"10.9.8.7", "127.0.0.1"})
    assert mod.local_ipv4_addresses() == {"10.9.8.7", mod.ME}, "the ioctl fallback"

    def broken():
        raise OSError("no interfaces")

    monkeypatch.setattr(mod, "_ipv4s_from_ioctl", broken)
    assert mod.local_ipv4_addresses() == {mod.ME}
    monkeypatch.setattr(mod, "_ipv4s_from_ioctl", lambda: set())
    assert mod.local_ipv4_addresses() == {mod.ME}


def test_this_hosts_real_addresses_are_usable_ipv4(tmp_path):
    mod = load_daemon(tmp_path)
    real = mod.local_ipv4_addresses()            # `ip -o -4 addr show`: read-only
    assert mod.ME in real
    for a in real:
        ip = ipaddress.IPv4Address(a)
        assert not (ip.is_loopback or ip.is_link_local), a


def test_main_async_reads_this_hosts_addresses_once_at_startup(tmp_path, caplog):
    caplog.set_level(logging.INFO)

    async def go():
        mod = make(tmp_path)
        calls = []

        def addresses():
            calls.append(1)
            return {mod.ME, TAILNET_ME}

        async def scan(exclude=()):
            await asyncio.sleep(0)
            return []

        _quiet_start(mod)
        mod.local_ipv4_addresses = addresses
        mod.discover_agents = scan
        main = asyncio.create_task(mod.main_async(install_signals=False))
        await asyncio.sleep(0.4)                   # several sweeps
        mod.request_stop()
        await asyncio.wait_for(main, 5)
        return mod, calls

    mod, calls = run(go())
    assert calls == [1] and mod._my_addresses == frozenset({mod.ME, TAILNET_ME})
    assert any("PROXY_GET" in m and TAILNET_ME in m for m in _daemon_msgs(caplog))


# --- the operator's view -----------------------------------------------------

def test_status_lists_the_extra_hosts_and_which_are_claimed(tmp_path, monkeypatch, capsys):
    mod = make(tmp_path, f"{X}\n{Y}\nnot-an-ip\n")
    mod.refresh_extra_hosts()
    mod.hosts[X] = object()                        # claimed (only the keys are published)
    mod._publish_state()
    mod.PID_FILE.write_text(str(os.getpid()))
    monkeypatch.setattr(sys, "argv", ["retro_chat_daemon.py", "--status"])
    mod.main()
    out = capsys.readouterr().out
    assert f"daemon running, pid={os.getpid()}" in out
    line = {ip: next(l for l in out.splitlines() if l.strip().startswith(ip)) for ip in (X, Y)}
    assert line[X].split()[-1] == "claimed"
    assert "not claimed" in line[Y] and "probed every sweep" in line[Y]
    for alarm in ("error", "fail", "down", "dead", "unreachable", "warn"):
        assert alarm not in line[Y].lower(), "an absent extra host is not an alarm"
    assert f"claimed: 1 agent(s): {X}" in out
    assert "'not-an-ip'" in out, "a bad entry in the file shows in --status"

    mod.PID_FILE.unlink()                          # not running: the configured list
    mod.main()
    out = capsys.readouterr().out
    assert "daemon not running" in out
    assert any(l.strip().startswith(X) and "configured" in l for l in out.splitlines())


def test_help_documents_the_extra_hosts(tmp_path, monkeypatch, capsys):
    mod = load_daemon(tmp_path)
    monkeypatch.setattr(sys, "argv", ["retro_chat_daemon.py", "--help"])
    with pytest.raises(SystemExit):
        mod.main()
    out = capsys.readouterr().out
    assert "extra-hosts.txt" in out and "RETRO_CHAT_EXTRA_HOSTS" in out
    assert "--status" in out and "IPv4" in out


# --- the suite itself --------------------------------------------------------

def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=test",
                    "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "core.hooksPath=/dev/null", *args],
                   check=True, capture_output=True, text=True, timeout=60)


def test_the_transition_skip_ends_once_the_history_has_the_feature(tmp_path):
    """This module skips ONLY against a daemon whose checkout never had the
    feature (an nsc-assistant older than it). It used to skip whenever the
    file lacked one function name, so renaming that function, inlining it or
    a merge that dropped the hunk would have turned every test here into a
    skip - and the office box would stop being claimed with run_all.sh green."""
    repo = tmp_path / "nsc"
    daemon = repo / "agent" / "tools" / "retro_chat_daemon.py"
    daemon.parent.mkdir(parents=True)
    _git(tmp_path, "init", "-q", str(repo))
    rel = "agent/tools/retro_chat_daemon.py"

    daemon.write_text("SUBNET = '192.168.1.'\n")
    _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", "a daemon that predates extra hosts")
    reason = predates_extra_hosts(daemon, repo)
    assert reason and "predates extra hosts" in reason, reason

    daemon.write_text(f"SUBNET = '192.168.1.'\nENV = '{FEATURE}'\n")
    assert predates_extra_hosts(daemon, repo) is None, "an uncommitted feature runs"
    _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", "extra hosts")
    assert predates_extra_hosts(daemon, repo) is None

    daemon.write_text("SUBNET = '192.168.1.'\nENV = 'RETRO_CHAT_RENAMED'\n")
    assert predates_extra_hosts(daemon, repo) is None, \
        "dropped after it landed (uncommitted): the tests run, and fail"
    _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", "the feature renamed away")
    assert predates_extra_hosts(daemon, repo) is None, \
        "dropped after it landed (committed): the tests run, and fail"

    plain = tmp_path / "plain" / "agent" / "tools" / "retro_chat_daemon.py"
    plain.parent.mkdir(parents=True)
    plain.write_text("SUBNET = '192.168.1.'\n")
    assert predates_extra_hosts(plain, tmp_path / "plain") is None, \
        "git cannot answer outside a checkout: run, and let a missing feature fail"
