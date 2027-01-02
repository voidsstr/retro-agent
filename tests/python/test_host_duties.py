"""The host-duty check must classify honestly, and must be able to say NO.

It exists because the dev host's duties are spread across three managers
(`systemctl --user`, system units, docker) and after a reboot "is everything
back?" took a dozen ad-hoc commands and three different status vocabularies.

The risk in a checker like this is that it can only ever say OK -- every
serious defect in this project reported success and was believed. So most of
what is asserted here is the NEGATIVE path: that a missing unit, a stopped
container, and a running-but-not-enabled service each produce a distinct,
visible fault, and that a service which has simply never been installed on this
host does NOT.

Nothing here touches the network or the fleet; the systemd/docker calls are
stubbed, so it runs in milliseconds on any machine.
"""
import importlib.util
import os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "scripts", "fleet", "host-duties.py")

spec = importlib.util.spec_from_file_location("host_duties", SRC)
hd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hd)


def _stub_systemctl(mapping):
    """Fake `systemctl is-active` / `is-enabled` from {(unit, verb): reply}."""
    def fake(user, verb, unit):
        return mapping.get((unit, verb), "not-found")
    return fake


def test_a_healthy_unit_is_ok(monkeypatch=None):
    hd._systemctl = _stub_systemctl({("u", "is-active"): "active",
                                     ("u", "is-enabled"): "enabled"})
    assert hd.check_unit("u", True, "u", "why")["state"] == "ok"


def test_a_dead_unit_is_a_fault():
    """The whole point: a unit that died must not read like one that is fine."""
    hd._systemctl = _stub_systemctl({("u", "is-active"): "failed",
                                     ("u", "is-enabled"): "enabled"})
    assert hd.check_unit("u", True, "u", "why")["state"] == "down"


def test_running_but_not_enabled_is_a_fault_even_though_it_is_active():
    """A hand-started service is invisible until the reboot that loses it.

    This is the failure this tool exists to surface: `is-active` says active,
    everything looks healthy, and the duty silently does not come back.
    """
    hd._systemctl = _stub_systemctl({("u", "is-active"): "active",
                                     ("u", "is-enabled"): "disabled"})
    r = hd.check_unit("u", True, "u", "why")
    assert r["state"] == "wont-survive-reboot", r
    assert r["state"] != "ok", "an unenabled service must never render as OK"


def test_never_installed_here_is_NOT_reported_as_an_outage():
    """"Not installed" and "crashed" must never render the same.

    claude-csbot and mohaa-server are named in the docs but have never run on
    this host. Rendering their absence as a fault would put a permanent red
    light on the board and train everyone to ignore it.
    """
    hd._systemctl = _stub_systemctl({})       # nothing exists
    for unit in ("claude-csbot", "mohaa-server"):
        assert unit in hd.NEVER_INSTALLED_HERE
        r = hd.check_unit(unit, True, unit, "why")
        assert r["state"] == "absent", (unit, r)
        assert r["state"] != "missing", "%s has never been installed here" % unit


def test_rtcw_is_no_longer_excused_as_never_installed():
    """The other half of the same rule, and the one that goes stale.

    `rtcw-server` was on NEVER_INSTALLED_HERE while it genuinely did not
    exist. It was installed on 2026-09-01 (:27963, ioRTCW 1.51c, proven
    two-box), and leaving it on the excuse list would render a REAL outage as
    the reassuring word "absent" -- forever, and silently. An excuse for a
    thing that now exists is worse than no excuse at all.
    """
    assert "rtcw-server" not in hd.NEVER_INSTALLED_HERE
    hd._systemctl = _stub_systemctl({})       # nothing exists
    r = hd.check_unit("rtcw-server", True, "RTCW", "why")
    assert r["state"] == "missing", r
    assert r["state"] != "absent", (
        "rtcw-server is installed on this host; its absence is a fault")


def test_a_unit_that_SHOULD_exist_but_does_not_is_a_fault():
    """The counterpart: an unlisted unit going missing is a real fault."""
    hd._systemctl = _stub_systemctl({})
    r = hd.check_unit("retro-chat-brain", True, "b", "why")
    assert r["state"] == "missing", r


def test_static_and_indirect_count_as_enabled():
    """Systemd has more than two enablement words; treating the others as
    'disabled' would cry wolf, and a checker that cries wolf gets ignored."""
    for word in ("enabled", "enabled-runtime", "static", "generated", "indirect", "alias"):
        hd._systemctl = _stub_systemctl({("u", "is-active"): "active",
                                         ("u", "is-enabled"): word})
        assert hd.check_unit("u", True, "u", "why")["state"] == "ok", word


def test_tribes2_is_checked_through_docker_not_systemd():
    """Tribes 2 needs a 2001 userland so it is a container.

    Anything enumerating the game servers through systemd alone gets
    `not-found` and silently drops a running server off the board -- which is
    exactly the bug CLAUDE.md records.
    """
    rows = hd._game_units()
    managers = {u: mgr for u, _lbl, mgr in rows}
    assert managers.get("tribes2-server") == "docker", (
        "Tribes 2 must not be probed as a systemd unit -- it would read "
        "not-found while the server is up")
    unit_names = [u for u, _ in hd.USER_UNITS]
    assert "tribes2-server" not in unit_names


def test_a_container_with_no_restart_policy_wont_survive_a_reboot(monkeypatch):
    """restart=no is the docker equivalent of a disabled unit."""
    hd._run = lambda cmd, timeout=15: (0, "true no", "")
    monkeypatch.setattr(hd.shutil, "which", lambda _x: "/usr/bin/docker")
    assert hd.check_docker("c", "why")["state"] == "wont-survive-reboot"


def test_a_stopped_container_is_down(monkeypatch):
    hd._run = lambda cmd, timeout=15: (0, "false unless-stopped", "")
    monkeypatch.setattr(hd.shutil, "which", lambda _x: "/usr/bin/docker")
    assert hd.check_docker("c", "why")["state"] == "down"


def test_a_running_container_with_a_restart_policy_is_ok(monkeypatch):
    hd._run = lambda cmd, timeout=15: (0, "true unless-stopped", "")
    monkeypatch.setattr(hd.shutil, "which", lambda _x: "/usr/bin/docker")
    assert hd.check_docker("c", "why")["state"] == "ok"


def test_linger_off_is_a_fault_because_it_silently_kills_every_user_unit():
    """Without linger NO --user unit starts until somebody logs in.

    It is the single point of failure for seven duties and completely silent:
    every unit still reads `enabled` while the box comes up with the fleet
    bridge dead. So `Linger=no` must be a fault, not a note.
    """
    hd._run = lambda cmd, timeout=15: (0, "Linger=no", "")
    assert hd.check_linger()["state"] == "down"

    hd._run = lambda cmd, timeout=15: (0, "Linger=yes", "")
    assert hd.check_linger()["state"] == "ok"


def test_cannot_ask_is_distinct_from_it_died():
    """Three states, never two: unknown is not a fault, down is."""
    hd._run = lambda cmd, timeout=15: (1, "", "no session")
    assert hd.check_linger()["state"] == "unknown"


def test_a_manager_that_cannot_be_asked_reads_unknown_not_down():
    """2026-12-16: journald died, the user manager stalled 10-40 s per call, and
    `systemctl --user is-active` timed out - this check then printed the chat
    brain, the daemon, the favourites agent, the game-server watchdog and the DOS
    bridge as DOWN while every one of them was running and answering. A reply
    that is not one of systemctl's own words means "could not ask"."""
    could_not_ask = [
        "ERROR:TimeoutExpired",                                   # _systemctl's marker
        "Failed to connect to bus: No medium found",
        "Failed to retrieve unit state: Transport endpoint is not connected",
        "",
    ]
    for reply in could_not_ask:
        hd._systemctl = _stub_systemctl({("u", "is-active"): reply,
                                         ("u", "is-enabled"): "enabled"})
        r = hd.check_unit("u", True, "u", "why")
        assert r["state"] == "unknown", (reply, r)
        assert r["state"] != "down"
        assert "could not ask" in r["detail"], r
        # Running, but enablement could not be read: still unknown, not OK.
        hd._systemctl = _stub_systemctl({("u", "is-active"): "active",
                                         ("u", "is-enabled"): reply})
        r = hd.check_unit("u", True, "u", "why")
        assert r["state"] == "unknown" and r["active"] == "active", (reply, r)
    # The negative path is untouched: a unit systemctl SAYS is failed is down.
    hd._systemctl = _stub_systemctl({("u", "is-active"): "failed",
                                     ("u", "is-enabled"): "enabled"})
    assert hd.check_unit("u", True, "u", "why")["state"] == "down"
    # ...and a unit that does not exist is still missing, not unknown.
    hd._systemctl = _stub_systemctl({("u", "is-active"): "inactive",
                                     ("u", "is-enabled"): "not-found"})
    assert hd.check_unit("u", True, "u", "why")["state"] == "missing"


def test_systemctl_user_as_root_is_pointed_at_uid_1000():
    """`systemctl --user` under root queries ROOT's manager, which holds none
    of these -- every service then reads "not found", indistinguishable from
    every service having died. The helper must set XDG_RUNTIME_DIR."""
    src = open(SRC).read()
    assert "XDG_RUNTIME_DIR" in src and "/run/user/1000" in src, (
        "the --user calls must be pointed at uid 1000's bus, or a root-run "
        "check reports the entire fleet as missing")


def test_every_duty_in_CLAUDE_md_s_host_services_table_is_covered():
    """The docs list seven host services; none may be quietly dropped."""
    covered = ({u for u, _ in hd.USER_UNITS} | {u for u, _ in hd.SYSTEM_UNITS}
               | {u for u, _lbl, _mgr in hd._game_units()})
    for required in ("retro-chat-daemon", "retro-chat-brain", "retro-gameindex",
                     "retro-gameservers-watch", "retro-dosgames-http",
                     "retro-pxe", "retro-dashboard-collector"):
        assert required in covered, "%s is a documented host duty" % required


def _repo_retro_units():
    """Every retro-*.service unit file tracked in the repo.

    `git ls-files`, not a recursive glob: the main tree holds dozens of
    worktrees under .claude/, and walking them would be slow and would count
    other branches' files.
    """
    import subprocess
    files = subprocess.run(["git", "-C", REPO, "ls-files", "*retro-*.service"],
                           capture_output=True, text=True, check=True).stdout
    return {os.path.basename(p)[:-len(".service")]
            for p in files.splitlines() if os.path.basename(p).startswith("retro-")}


def _uncovered(user_units, system_units):
    covered = {u for u, _ in user_units} | {u for u, _ in system_units}
    return _repo_retro_units() - covered


def test_every_retro_unit_the_repo_ships_is_a_checked_host_duty():
    """A retro-* service the repo installs must be one host-duties checks.

    retro-autodeploy ran on this host from 2026-09 without appearing here, so
    the command you run after a reboot to ask "is the host back?" would have
    answered ALL HOST DUTIES UP with it dead or never re-enabled - and it is
    the only thing that carries a newly staged title (or a deploy-generation
    bump) to a box that is already provisioned. Asserted against the unit
    FILES rather than a second hand-kept list, so the next new unit cannot be
    forgotten the same way.
    """
    units = _repo_retro_units()
    assert "retro-autodeploy" in units, (
        "scripts/game-servers/units/retro-autodeploy.service should exist; "
        "the glob is broken if it cannot see it")
    # The pre-2026-09-28 list: the check below must have been able to see the gap.
    old_user_units = [r for r in hd.USER_UNITS if r[0] != "retro-autodeploy"]
    assert _uncovered(old_user_units, hd.SYSTEM_UNITS) == {"retro-autodeploy"}
    # And the fixed list covers every one of them.
    assert _uncovered(hd.USER_UNITS, hd.SYSTEM_UNITS) == set(), (
        "retro-* unit(s) installed from the repo but never checked by "
        "host-duties: %s" % sorted(_uncovered(hd.USER_UNITS, hd.SYSTEM_UNITS)))


def test_autodeploy_is_a_user_unit_and_a_dead_one_is_a_fault():
    """It is a --user unit (so it also rides on linger), and down means DOWN."""
    assert "retro-autodeploy" in {u for u, _ in hd.USER_UNITS}
    hd._systemctl = _stub_systemctl({("retro-autodeploy", "is-active"): "failed",
                                     ("retro-autodeploy", "is-enabled"): "enabled"})
    r = hd.check_unit("retro-autodeploy", True, "retro-autodeploy", "why")
    assert r["state"] == "down", r


def test_game_servers_come_from_gameservers_py_not_a_second_hand_kept_list():
    """One source of truth for what this host runs.

    host-duties.py used to keep its own copy of the game-server list, and it
    rotted exactly as a duplicate does: by 2026-09-01 it named NINE servers
    while the host ran twenty-four -- so the tool you run after a reboot to
    ask "is the host back?" answered ALL HOST DUTIES UP with fifteen servers
    it had never heard of, any of which could have been dead.

    So: every row gameservers.py declares must appear, and the module must not
    reintroduce a hardcoded list beside it.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "gameservers",
        os.path.join(REPO, "scripts", "game-servers", "gameservers.py"))
    gs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gs)

    got = {u for u, _lbl, _mgr in hd._game_units()}
    for row in gs.SERVERS:
        assert row["unit"] in got, (
            "%s is declared in gameservers.py and missing from host-duties"
            % row["unit"])
    for row in gs.PROXIES:
        assert row["unit"] in got, row["unit"]

    # The servers added 2026-09-01 are the concrete case this guards.
    for unit in ("rtcw-server", "doom3-server", "deusex-server",
                 "unrealgold-server", "ssam-tfe-server", "ssam-tse-server",
                 "shogo-server", "descent3-server", "farcry-server"):
        assert unit in got, unit

    src = open(SRC).read()
    assert "GAME_UNITS = [" not in src, (
        "the hand-kept game-server list is back; it is the thing that rotted")


# --- the fleet brain's web bridge (2026-11-30) ----------------------------------
# scripts/retro_brain_web_bridge.py carries the LAN party site's admin chats to
# the chat brain. Its unit being `active` says nothing about whether its token
# works or the site answers, so it is checked through the status file it
# rewrites every few seconds - and, as everywhere here, mostly on the NO path.

def _unit_text(rel):
    with open(os.path.join(REPO, rel)) as fh:
        return fh.read()


def test_the_web_bridge_is_a_user_duty_and_the_omen_fan_service_a_system_one():
    """Both units ship with this change; once committed, the repo-unit check
    above demands each be a checked duty - and in the right manager."""
    user = {u for u, _ in hd.USER_UNITS}
    system = {u for u, _ in hd.SYSTEM_UNITS}
    assert "retro-brain-web-bridge" in user and "retro-brain-web-bridge" not in system
    assert "retro-omen-fan" in system and "retro-omen-fan" not in user
    assert "WantedBy=default.target" in _unit_text("scripts/retro-brain-web-bridge.service")
    assert "WantedBy=multi-user.target" in _unit_text("scripts/omen/retro-omen-fan.service")
    # a dead bridge unit is DOWN, a never-installed one is MISSING - neither is "absent"
    assert "retro-brain-web-bridge" not in hd.NEVER_INSTALLED_HERE
    hd._systemctl = _stub_systemctl({})
    assert hd.check_unit("retro-brain-web-bridge", True, "b", "why")["state"] == "missing"
    hd._systemctl = _stub_systemctl({("retro-brain-web-bridge", "is-active"): "failed",
                                     ("retro-brain-web-bridge", "is-enabled"): "enabled"})
    assert hd.check_unit("retro-brain-web-bridge", True, "b", "why")["state"] == "down"


def _status(tmp_path, **fields):
    import time as _time
    now = _time.time()          # probe_outputs() reads the real clock
    st = {"pid": 1, "version": "1.0.0", "site": "https://retrogamecrew.com",
          "startedAt": now - 3600, "updatedAt": now - 3, "state": "ok", "detail": "polling",
          "siteOkAt": now - 10, "lastError": None, "jobs": {"running": 1},
          "brainHeartbeatAgeS": 4.0}
    st.update(fields)
    p = tmp_path / "web-bridge.status.json"
    p.write_text(__import__("json").dumps(st))
    return str(p), now


def test_a_healthy_web_bridge_is_ok(tmp_path):
    path, now = _status(tmp_path)
    r = hd.check_web_bridge(path, now)
    assert r["state"] == "ok", r
    assert "retrogamecrew.com" in r["detail"] and "1 job(s)" in r["detail"]


def test_a_bridge_facing_a_brain_from_before_web_chats_says_so(tmp_path):
    """The bridge refuses every admin chat while the running brain has not
    declared web chats (2026-11-30 review) - it still reaches the site, so the
    probe stays ok, but the operator must read why chats fail and what to do."""
    path, now = _status(tmp_path, brainWebProblem="no processor.features.json: the "
                                                  "running brain predates web chats")
    r = hd.check_web_bridge(path, now)
    assert r["state"] == "ok"
    assert "cannot take web chats (no processor.features.json" in r["detail"]
    assert "restart retro-chat-brain" in r["detail"]
    path, now = _status(tmp_path, brainWebProblem=None)
    assert "cannot take web chats" not in hd.check_web_bridge(path, now)["detail"]


def test_a_web_bridge_that_cannot_reach_the_site_is_DOWN_while_its_unit_is_active(tmp_path):
    """No token, a wrong one, or no network: the unit is happily `active` and
    the admins' page says "offline". The probe must say DOWN, with the reason."""
    path, now = _status(tmp_path, siteOkAt=None, state="refused",
                        detail="the site answered 404: the token is wrong",
                        lastError="the site answered 404")
    r = hd.check_web_bridge(path, now)
    assert r["state"] == "down" and "404" in r["detail"], r
    path, now = _status(tmp_path, siteOkAt=now - 900, state="network",
                        detail="cannot reach the site: timed out")
    r = hd.check_web_bridge(path, now)
    assert r["state"] == "down" and "900" in r["detail"], r
    path, now = _status(tmp_path, siteOkAt=None, state="no_token",
                        detail="no LANPARTY_BRAIN_BRIDGE_TOKEN in the environment",
                        lastError="no LANPARTY_BRAIN_BRIDGE_TOKEN", startedAt=now - 5)
    assert hd.check_web_bridge(path, now)["state"] == "down", \
        "a missing token is a fault at once, not 'still starting'"


def test_a_web_bridge_that_stopped_or_hung_is_DOWN(tmp_path):
    path, now = _status(tmp_path, state="stopped")
    assert hd.check_web_bridge(path, now)["state"] == "down"
    path, now = _status(tmp_path)
    path, now = _status(tmp_path, updatedAt=now - 600)
    r = hd.check_web_bridge(path, now)
    assert r["state"] == "down" and "hung or dead" in r["detail"], r
    r = hd.check_web_bridge(str(tmp_path / "no-such-file.json"), now)
    assert r["state"] == "down" and "not running" in r["detail"], r


def test_cannot_read_the_web_bridge_status_is_unknown_not_down(tmp_path):
    """Three states, never two."""
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert hd.check_web_bridge(str(bad), 1.0)["state"] == "unknown"
    assert hd.check_web_bridge(str(tmp_path), 1.0)["state"] == "unknown"     # a directory
    path, now = _status(tmp_path, updatedAt="yesterday")
    assert hd.check_web_bridge(path, now)["state"] == "unknown"
    path, now = _status(tmp_path)
    path, now = _status(tmp_path, siteOkAt=None, startedAt=now - 10,
                        state="starting", detail="not polled yet")
    assert hd.check_web_bridge(path, now)["state"] == "unknown"           # just started
    path, now = _status(tmp_path, siteOkAt=None, startedAt=now + 86400,
                        state="starting", detail="not polled yet")
    assert hd.check_web_bridge(path, now)["state"] == "down", \
        "a start time in the future (clock moved back) is not 'just started'"


def test_the_web_bridge_probe_is_one_of_the_post_conditions_and_counts_as_a_fault(
        tmp_path, monkeypatch):
    monkeypatch.setattr(hd, "_run", lambda cmd, timeout=15: (1, "", ""))
    path, now = _status(tmp_path, siteOkAt=None, state="refused", detail="404")
    monkeypatch.setattr(hd, "BRIDGE_STATUS", path)
    probes = hd.probe_outputs()
    bridge = [p for p in probes if p["probe"] == "fleet brain web bridge reaches the site"]
    assert len(bridge) == 1 and bridge[0]["state"] == "down"
    src = open(SRC).read()
    assert 'faults += [p for p in probes if p["state"] == "down"]' in src


# --- the shared knowledge service (scripts/knowledge/, 2026-12-15) ----------------

def _kstatus(tmp_path, **fields):
    import json as _json
    import time as _time
    now = _time.time()
    st = {"v": 1, "ts": now - 5, "phase": "ready", "pid": os.getpid(), "started": now - 7200,
          "code_rev": "abc123def456", "home_private": True, "docs": 3200, "chunks": 41000,
          "embedded_pct": 99.5, "todo": 10,
          "embedder": {"state": "ready", "model": "BAAI/bge-small-en-v1.5", "reason": None,
                       "last_embed_ts": now - 60},
          "sources": {"repos": {"last_ok": now - 100, "last_error": None, "every_s": 900.0}},
          "spool": {"pending": 0, "bad": 0, "done": 4, "oldest_s": None,
                    "dir": str(tmp_path / "spool")},
          "redaction": {"state": "ok", "problems": {}, "literals": {"secrets_env": 40}}}
    for k, v in fields.items():
        if isinstance(v, dict) and isinstance(st.get(k), dict):
            st[k] = dict(st[k], **v)
        else:
            st[k] = v
    p = tmp_path / "status.json"
    p.write_text(_json.dumps(st))
    return str(p), now


def _kbrain(tmp_path, **fields):
    import json as _json
    b = {"v": 1, "ts": 1.0, "enabled": {"capture": True, "inject": True},
         "spool_dir": str(tmp_path / "spool"), "turns_recorded": 12, "spool_failures": 0}
    b.update(fields)
    p = tmp_path / "brain.knowledge.json"
    p.write_text(_json.dumps(b))
    return str(p)


def _kcheck(tmp_path, path, now, **kw):
    kw.setdefault("brain_path", str(tmp_path / "no-brain-file.json"))
    kw.setdefault("checkout_rev", "abc123def456")
    return hd.check_knowledge(path, now, **kw)


def test_the_knowledge_service_is_a_user_duty_and_its_probe_a_post_condition():
    assert "retro-knowledge" in {u for u, _ in hd.USER_UNITS}
    unit = _unit_text("scripts/retro-knowledge.service")
    assert "WantedBy=default.target" in unit and "RestartPreventExitStatus=2 3" in unit
    src = open(SRC).read()
    assert "out.append(check_knowledge())" in src


def test_a_healthy_knowledge_service_is_ok_and_not_degraded(tmp_path):
    path, now = _kstatus(tmp_path)
    r = _kcheck(tmp_path, path, now, brain_path=_kbrain(tmp_path))
    assert r["state"] == "ok" and r["degraded"] is False and r["info"] is None, r
    assert "41000 chunks" in r["detail"] and "99.5% embedded" in r["detail"]


def test_a_dead_stopped_stale_or_paused_knowledge_service_is_DOWN(tmp_path):
    r = _kcheck(tmp_path, str(tmp_path / "absent.json"), 1.0)
    assert r["state"] == "down" and "not running" in r["detail"]
    path, now = _kstatus(tmp_path)
    r = _kcheck(tmp_path, path, now + 600)
    assert r["state"] == "down" and "hung or dead" in r["detail"]
    path, now = _kstatus(tmp_path, phase="stopped")
    assert _kcheck(tmp_path, path, now)["state"] == "down"
    path, now = _kstatus(tmp_path, pid=4194304 + 4321)         # above any pid_max: gone
    r = _kcheck(tmp_path, path, now)
    assert r["state"] == "down" and "is gone" in r["detail"], r
    # fail-closed redaction pauses chat memory: an outage, with the way out named
    path, now = _kstatus(tmp_path, phase="paused",
                         redaction={"state": "paused",
                                    "problems": {"secrets_env": "count dropped (40 -> 31)"}})
    r = _kcheck(tmp_path, path, now)
    assert r["state"] == "down" and "count dropped (40 -> 31)" in r["detail"]
    assert "literals --accept" in r["detail"]


def test_unreadable_or_starting_knowledge_status_is_unknown_not_down(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert _kcheck(tmp_path, str(bad), 1.0)["state"] == "unknown"
    assert _kcheck(tmp_path, str(tmp_path), 1.0)["state"] == "unknown"      # a directory
    path, now = _kstatus(tmp_path, ts="yesterday")
    assert _kcheck(tmp_path, path, now)["state"] == "unknown"
    path, now = _kstatus(tmp_path, phase="starting")
    assert _kcheck(tmp_path, path, now)["state"] == "unknown"


def test_a_knowledge_service_that_answers_worse_is_ok_but_DEGRADED(tmp_path):
    cases = [
        (dict(embedder={"state": "unavailable", "reason": "ImportError"}), "keyword-only"),
        (dict(todo=500, embedder={"last_embed_ts": 1.0}, started=1.0), "embedding stalled"),
        (dict(home_private=False), "NOT private"),
        (dict(spool={"pending": 3, "oldest_s": 900.0}), "not taken in"),
    ]
    for fields, words in cases:
        path, now = _kstatus(tmp_path, **fields)
        r = _kcheck(tmp_path, path, now)
        assert r["state"] == "ok" and r["degraded"] is True and words in r["detail"], (fields, r)


def test_a_failing_source_degrades_only_after_twice_its_interval_and_not_once_recovered(tmp_path):
    import time as _time
    now = _time.time()
    failing = {"repos": {"last_ok": now - 1000, "last_error": "repos:OSError",
                         "last_error_ts": now - 30, "every_s": 900.0}}
    path, now = _kstatus(tmp_path, sources=failing)
    assert _kcheck(tmp_path, path, now)["degraded"] is False            # 1000 s < 2 x 900 s
    failing["repos"]["last_ok"] = now - 2000
    path, now = _kstatus(tmp_path, sources=failing)
    r = _kcheck(tmp_path, path, now)
    assert r["degraded"] and "source repos failing" in r["detail"] and "repos:OSError" in r["detail"]
    failing["repos"].update(last_ok=now - 5, last_error_ts=now - 2000)   # it recovered
    path, now = _kstatus(tmp_path, sources=failing)
    assert _kcheck(tmp_path, path, now)["degraded"] is False


def test_the_brain_side_of_shared_memory_is_checked_too(tmp_path):
    path, now = _kstatus(tmp_path)
    r = _kcheck(tmp_path, path, now,
                brain_path=_kbrain(tmp_path, spool_failures=2, last_spool_error="PermissionError"))
    assert r["degraded"] and "failed to record 2 turn(s) (PermissionError)" in r["detail"]
    r = _kcheck(tmp_path, path, now, brain_path=_kbrain(tmp_path, spool_dir="/elsewhere/spool"))
    assert r["degraded"] and "/elsewhere/spool" in r["detail"]
    (tmp_path / "brain.knowledge.json").write_text("{torn")
    r = _kcheck(tmp_path, path, now, brain_path=str(tmp_path / "brain.knowledge.json"))
    assert r["state"] == "ok" and r["degraded"] and "cannot be read" in r["detail"]


def test_a_knowledge_service_running_older_code_gets_an_info_line(tmp_path):
    path, now = _kstatus(tmp_path)
    r = _kcheck(tmp_path, path, now, checkout_rev="fedcba987654")
    assert r["state"] == "ok" and not r["degraded"]
    assert "restart retro-knowledge" in r["info"] and "abc123def456" in r["info"]


def test_a_dead_knowledge_service_counts_as_a_host_fault(tmp_path, monkeypatch):
    monkeypatch.setattr(hd, "_run", lambda cmd, timeout=15: (1, "", ""))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "absent.json"))
    probes = hd.probe_outputs()
    k = [p for p in probes if p["probe"] == "shared knowledge service (retro-knowledge)"]
    assert len(k) == 1 and k[0]["state"] == "down"


# ── the idea builder (2027-01-02) ─────────────────────────────────────────
def test_the_idea_builder_and_its_web_server_are_user_duties():
    user = {x for x, _ in hd.USER_UNITS}
    assert {"retro-brain-idea-builder", "retro-ideas-http"} <= user
    for unit in ("retro-brain-idea-builder", "retro-ideas-http"):
        assert "WantedBy=default.target" in _unit_text("scripts/%s.service" % unit)
        assert unit not in hd.NEVER_INSTALLED_HERE
    # the installer enables both, so they come back after a reboot (with linger)
    inst = _unit_text("scripts/install-idea-builder.sh")
    assert 'enable "$UNIT" "$HTTP"' in inst


def _builder_status(tmp_path, **fields):
    import json as _json
    import time as _time
    now = _time.time()
    st = {"pid": 1, "version": "idea-builder-2", "startedAt": now - 3600, "updatedAt": now - 5,
          "detail": "idle: nothing approved to build", "idea": None, "lastError": None, "pollS": 60}
    st.update(fields)
    p = tmp_path / "status.json"
    p.write_text(_json.dumps(st))
    return str(p), now


def test_the_idea_builder_probe_reads_its_status_file(tmp_path):
    path, now = _builder_status(tmp_path)
    assert hd.check_idea_builder(path, now)["state"] == "ok"
    # idle and stale -> down
    path, now = _builder_status(tmp_path, updatedAt=__import__("time").time() - 900)
    assert hd.check_idea_builder(path, now)["state"] == "down"
    # a long build is not a hang...
    path, now = _builder_status(tmp_path, idea="7", updatedAt=__import__("time").time() - 1800)
    assert hd.check_idea_builder(path, now)["state"] == "ok"
    # ...a site that refuses the builder is a fault
    path, now = _builder_status(tmp_path, lastError="site: HTTP 401")
    r = hd.check_idea_builder(path, now)
    assert r["state"] == "down" and "401" in r["detail"]
    # no local host answering is waiting, not an outage (the GPUs are off on purpose)
    path, now = _builder_status(tmp_path, detail="no local AI host answers (spark: down); not claiming")
    assert hd.check_idea_builder(path, now)["state"] == "ok"
    assert hd.check_idea_builder(str(tmp_path / "none.json"))["state"] == "down"
