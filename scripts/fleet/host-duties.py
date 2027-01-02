#!/usr/bin/env python3
r"""Did every host duty come back after the reboot -- and will it come back next time?

WHY THIS EXISTS. The dev host (192.168.1.132) carries the services the whole
fleet depends on, spread across THREE managers: `systemctl --user`, system
units, and docker. After a reboot on 2026-08-30 the question "is everything
back?" took a dozen ad-hoc commands and a careful reading of three different
status vocabularies. This makes it one command.

IT ASKS TWO SEPARATE QUESTIONS, because they have different answers:

  * **Is it running NOW?**  -- and not merely "active": a unit can be active
    while the thing it supervises is wedged, so where a duty has an observable
    output (a game server's query reply, the dashboard's state.json, ollama's
    API, the brain's heartbeat) this PROBES THAT OUTPUT.  Verify the
    post-condition, not the return value.
  * **Will it come back after the NEXT boot?**  -- a service started by hand is
    invisible until the reboot that loses it.  That means `enabled`, and for
    `--user` units it ALSO means the user has **linger** on, or none of them
    start until somebody logs in.  Linger is the single point of failure for
    seven of these duties and nothing else reports it.

THREE STATES, NEVER TWO.  "Not installed", "cannot ask", and "it died" are
different calls to action and only the last is a fault.  `claude-csbot` and the
`rtcw`/`mohaa` servers have never existed on this host; rendering their absence
as an outage would put a permanent red light on the board and train everyone to
ignore it.

    python3 scripts/fleet/host-duties.py            # full report
    python3 scripts/fleet/host-duties.py --quiet    # only problems
    python3 scripts/fleet/host-duties.py --json     # for tooling

Exit 0 = every duty is up and will survive a reboot.  Exit 1 = something is
down or would not come back.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --- the duties -------------------------------------------------------------
# (unit, manager, human name, why it matters)
USER_UNITS = [
    ("retro-chat-daemon",       "LAN bridge that claims retro agents"),
    ("retro-chat-brain",        "Claude Agent SDK processor answering chat prompts"),
    ("retro-gameindex",         "favourites agent - keeps in-game server lists live"),
    ("retro-gameservers-watch", "watchdog - restarts game servers that die"),
    ("retro-dosgames-http",     "HTTP bridge for the DOS game catalog"),
    # Missing until 2026-09-28, while it ran: the only thing that carries a
    # newly staged title, or a _deploy_generation.txt bump, to a box that is
    # already provisioned (the agent's startup GAMESYNC idles on the marker).
    # Dead or not enabled, nothing else notices - the library grows and the
    # boxes silently stop following it.
    ("retro-autodeploy",        "carries library changes to each box as it comes online"),
    # 2026-11-30: the LAN party site's admin "Fleet brain" chats reach the brain
    # only through this outbound long-poller. Dead, the site just says "offline".
    ("retro-brain-web-bridge",  "relays the LAN party site's admin chats to the chat brain"),
    # 2026-12-15: the retro chat's shared memory - every chat's turns, the fleet
    # records and the code, searchable by the brain (scripts/README-knowledge.md).
    ("retro-knowledge",         "shared memory + fleet/code search the chat brain draws on"),
    # 2027-01-02: builds the LAN party ideas a host approved, with local AI only,
    # and serves the web pages it made (scripts/README-chat-brain.md, "The idea
    # builder"). Both installed by scripts/install-idea-builder.sh.
    ("retro-brain-idea-builder", "builds host-approved LAN party ideas with local AI only"),
    ("retro-ideas-http",        "serves the idea builder's web pages on the LAN (:8182)"),
]
# GAME SERVERS ARE NOT LISTED HERE. They are read from
# `scripts/game-servers/gameservers.py`, which is the one place that declares
# what this host runs and which process manager owns each row.
#
# This list used to be a hand-kept copy and it rotted exactly as you would
# expect: by 2026-09-01 it named nine servers while the host ran twenty-four,
# so `host-duties.py` -- the thing you run after a reboot to ask "is the host
# back?" -- answered YES with fifteen servers it had never heard of, half of
# them possibly dead. A second list of the same facts is a second thing to
# forget.
def _game_units():
    """(unit, label, manager) for every game server, from gameservers.py."""
    sys.path.insert(0, os.path.join(REPO, "scripts", "game-servers"))
    try:
        import gameservers
    except Exception:                       # pragma: no cover - defensive
        # Fall back to the minimum we can assert without that module rather
        # than silently reporting an empty, all-green game-server section.
        return [("cs16-server", "CS 1.6", "systemd")]
    rows = [(s["unit"], s["label"], s.get("manager", "systemd"))
            for s in gameservers.SERVERS]
    rows += [(p["unit"], p["label"], "systemd") for p in gameservers.PROXIES]
    return rows
SYSTEM_UNITS = [
    ("retro-pxe",                 "proxyDHCP + TFTP for network-installing the fleet"),
    ("retro-dashboard-collector", "gathers everything into /run/retro-dashboard/state.json"),
    ("ollama",                    "the 5090 inference engine the capability gate calls"),
    # 2026-11-30: root owner of the OMEN 45L's case fans; the brain's omen_status /
    # omen_set_fan reach it only through /run/retro-omen-fan/omen.sock. A system
    # unit, installed with sudo by scripts/omen/install-omen-fan-service.sh.
    ("retro-omen-fan",            "root owner of the host's OMEN case fans (the brain's omen tools)"),
]
# Tribes 2 needs a 2001 userland, so it is a container, not a unit.  Anything
# enumerating the game servers via systemd alone silently drops it.
# Tribes 2 is a docker container, not a unit, and gameservers.py is what says
# so (`manager: "docker"`). Anything enumerating the game servers via systemd
# alone silently drops it.

# Named here so their ABSENCE is reported as "never installed", not as an
# outage.  All three are referenced in docs but have never run on this host.
# `rtcw-server` came OFF this list on 2026-09-01 - it is really installed now
# (:27963), so treating its absence as "never installed here" would hide a
# genuine outage behind a reassuring word.
NEVER_INSTALLED_HERE = {"claude-csbot", "mohaa-server"}


def _run(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except FileNotFoundError:
        return 127, "", "no such binary"
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"


def _user_env():
    """`systemctl --user` under root queries ROOT's manager, which holds none of
    these -- every service then reads "not found", which is indistinguishable
    from every service having died.  Point it at uid 1000's bus explicitly."""
    env = dict(os.environ)
    if os.geteuid() == 0:
        env.setdefault("XDG_RUNTIME_DIR", "/run/user/1000")
    return env


def _systemctl(user, *args):
    cmd = ["systemctl"] + (["--user"] if user else []) + list(args)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                           env=_user_env() if user else None)
        return (p.stdout or "").strip() or (p.stderr or "").strip()
    except Exception as e:                                   # noqa: BLE001
        return "ERROR:%s" % type(e).__name__


# What `systemctl is-active` / `is-enabled` themselves print. Anything else -
# _systemctl's "ERROR:TimeoutExpired", a "Failed to connect to bus" line,
# "Transport endpoint is not connected", nothing at all - means the manager could
# not be ASKED. That is "unknown", never "down": on 2026-12-16 the user manager
# stalled 10-40 s per call (journald was dead, so every log line it wrote waited
# out a 10 s send timeout) and this check printed five healthy services, the
# chat brain among them, as DOWN.
IS_ACTIVE_WORDS = {"active", "reloading", "inactive", "failed", "activating",
                   "deactivating", "maintenance", "refreshing", "unknown",
                   "not-found"}
IS_ENABLED_WORDS = {"enabled", "enabled-runtime", "linked", "linked-runtime",
                    "alias", "masked", "masked-runtime", "static", "indirect",
                    "disabled", "generated", "transient", "bad", "not-found"}


def check_unit(unit, user, name, why):
    active = _systemctl(user, "is-active", unit)
    enabled = _systemctl(user, "is-enabled", unit)
    row = {"unit": unit, "name": name, "why": why,
           "manager": "systemd --user" if user else "systemd (system)",
           "active": active, "enabled": enabled}
    if active not in IS_ACTIVE_WORDS or enabled not in IS_ENABLED_WORDS:
        bad = active if active not in IS_ACTIVE_WORDS else enabled
        row.update(state="unknown",
                   active=active if active in IS_ACTIVE_WORDS else "?",
                   enabled=enabled if enabled in IS_ENABLED_WORDS else "?",
                   detail="could not ask %s: %s" % (
                       row["manager"], (bad or "no answer").splitlines()[0][:80]))
        return row
    if enabled in ("not-found",) and active in ("inactive", "unknown", "not-found"):
        row["state"] = "absent" if unit in NEVER_INSTALLED_HERE else "missing"
    elif active != "active":
        row["state"] = "down"
    elif enabled not in ("enabled", "enabled-runtime", "static",
                         "generated", "indirect", "alias"):
        # Running, but started by hand: invisible until the reboot that loses it.
        row["state"] = "wont-survive-reboot"
    else:
        row["state"] = "ok"
    return row


def check_docker(name, why):
    row = {"unit": name, "name": name, "why": why, "manager": "docker"}
    if not shutil.which("docker"):
        row.update(state="unknown", active="?", enabled="?",
                   detail="docker not installed")
        return row
    rc, out, _ = _run(["docker", "inspect", "-f",
                       "{{.State.Running}} {{.HostConfig.RestartPolicy.Name}}", name])
    if rc != 0:
        row.update(state="missing", active="not-found", enabled="not-found")
        return row
    running, policy = (out.split() + ["", ""])[:2]
    row["active"] = "active" if running == "true" else "inactive"
    row["enabled"] = policy
    # A container with restart=no is the docker equivalent of a disabled unit.
    if running != "true":
        row["state"] = "down"
    elif policy in ("no", "", "none"):
        row["state"] = "wont-survive-reboot"
    else:
        row["state"] = "ok"
    return row


def check_linger():
    """Without linger, NO --user unit starts until somebody logs in.

    That is the single point of failure for seven duties here, and it is
    completely silent: everything reads `enabled`, and the box still comes up
    with the whole fleet bridge dead.
    """
    user = os.environ.get("SUDO_USER") or os.environ.get("USER") or "voidsstr"
    out = _systemctl(False, "show-user", user) if False else ""
    rc, out, _ = _run(["loginctl", "show-user", user, "-p", "Linger"])
    val = out.split("=", 1)[1].strip() if "=" in out else "?"
    return {"user": user, "linger": val,
            "state": "ok" if val == "yes" else ("unknown" if val == "?" else "down")}


# The web bridge rewrites this file every few seconds (scripts/retro_brain_web_bridge.py,
# status_payload()). `siteOkAt` is the last request the SITE answered - polls and
# replies alike - so "active" with a wrong token or an unreachable site still
# reads as the outage it is.
BRIDGE_STATUS = os.path.join(os.environ.get("RETRO_CHAT_ROOT", "/tmp/retro-chat"),
                             "web-bridge.status.json")
BRIDGE_STALE_S = 120


IDEA_BUILDER_STATUS = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid(),
                                   "retro-idea-builder", "status.json")
IDEA_BUILDER_STALE_S = 300       # idle ticks rewrite it every poll_s (60 s)
IDEA_BUILD_MAX_S = 4 * 3600      # a build in progress writes nothing until it ends


def check_idea_builder(path=None, now=None):
    """Is the idea builder polling the site?  `down` (no status, stale, the
    site refusing it), `unknown` (unreadable), `ok` - and ok when no local AI
    host answers, because the Spark and the 5090 are switched off on purpose;
    the detail says it is waiting."""
    path = path or IDEA_BUILDER_STATUS
    now = time.time() if now is None else now
    probe = "idea builder polls the site"
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"probe": probe, "state": "down",
                "detail": "no status file at %s - the builder is not running" % path}
    except OSError as e:
        return {"probe": probe, "state": "unknown", "detail": "cannot read %s: %s" % (path, e)}
    except ValueError:
        return {"probe": probe, "state": "unknown", "detail": "%s is not valid JSON" % path}
    if not isinstance(st, dict) or not isinstance(st.get("updatedAt"), (int, float)):
        return {"probe": probe, "state": "unknown", "detail": "%s has no updatedAt" % path}
    age = now - st["updatedAt"]
    building = st.get("idea") is not None
    limit = IDEA_BUILD_MAX_S if building else max(IDEA_BUILDER_STALE_S, 3 * int(st.get("pollS") or 60))
    if age > limit:
        return {"probe": probe, "state": "down",
                "detail": "status not updated for %.0fs (%s) - the builder is hung or dead"
                          % (age, "building idea %s" % st["idea"] if building else "idle")}
    if st.get("lastError"):
        return {"probe": probe, "state": "down", "detail": str(st["lastError"])[:200]}
    return {"probe": probe, "state": "ok", "detail": str(st.get("detail") or "polling")[:200]}


def check_ideas_http(url="http://127.0.0.1:8182/"):
    """The web-page server answers its index - `active` is not evidence."""
    rc, so, se = _run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "5", url], timeout=10)
    code = (so or "").strip()
    return {"probe": "idea web pages served on :8182", "detail": "%s -> %s" % (url, code or "no answer"),
            "state": "ok" if code == "200" else "down"}


def check_web_bridge(path=None, now=None):
    """Is the web bridge actually reaching the site?  Three states, never two:
    `down` (no status, a stale one, a stopped bridge, or no answer from the
    site), `unknown` (cannot read it, or just started), `ok`."""
    path = path or BRIDGE_STATUS
    now = time.time() if now is None else now
    probe = "fleet brain web bridge reaches the site"
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"probe": probe, "state": "down",
                "detail": "no status file at %s - the bridge is not running" % path}
    except OSError as e:
        return {"probe": probe, "state": "unknown", "detail": "cannot read %s: %s" % (path, e)}
    except ValueError:
        return {"probe": probe, "state": "unknown", "detail": "%s is not valid JSON" % path}
    if not isinstance(st, dict) or not isinstance(st.get("updatedAt"), (int, float)):
        return {"probe": probe, "state": "unknown", "detail": "%s has no updatedAt" % path}
    site = st.get("site") or "the site"
    if st.get("state") == "stopped":
        return {"probe": probe, "state": "down", "detail": "the bridge for %s is stopped" % site}
    age = now - st["updatedAt"]
    if age > BRIDGE_STALE_S:
        return {"probe": probe, "state": "down",
                "detail": "status not updated for %.0fs - the bridge is hung or dead" % age}
    ok_at = st.get("siteOkAt")
    if not isinstance(ok_at, (int, float)):
        started = st.get("startedAt")
        # "just started" only for a start time in the last minute - one in the
        # FUTURE (the clock moved back) must not read as starting up forever
        if not st.get("lastError") and isinstance(started, (int, float)) \
                and 0 <= now - started < 60:
            return {"probe": probe, "state": "unknown",
                    "detail": "started %.0fs ago, no answer from %s yet" % (now - started, site)}
        return {"probe": probe, "state": "down", "detail": "never reached %s: %s"
                % (site, st.get("detail") or st.get("state") or "no request answered")}
    if now - ok_at > BRIDGE_STALE_S:
        return {"probe": probe, "state": "down", "detail": "no answer from %s for %.0fs: %s"
                % (site, now - ok_at, st.get("detail") or st.get("lastError") or "?")}
    jobs = st.get("jobs") if isinstance(st.get("jobs"), dict) else {}
    hb = st.get("brainHeartbeatAgeS")
    brain = "" if isinstance(hb, (int, float)) and hb <= BRIDGE_STALE_S else \
        " - BUT the chat brain's heartbeat is stale, so admin chats fail"
    too_old = st.get("brainWebProblem")
    if not brain and isinstance(too_old, str) and too_old:
        # alive but from before web chats: the bridge refuses every admin chat
        brain = (" - BUT the running chat brain cannot take web chats (%s): restart "
                 "retro-chat-brain" % too_old[:120])
    return {"probe": probe, "state": "ok",
            "detail": "polling %s (last answer %.0fs ago), %s job(s) running%s"
                      % (site, now - ok_at, jobs.get("running", 0), brain)}


# The knowledge service rewrites status.json every 30 s (scripts/knowledge/service.py);
# the brain rewrites brain.knowledge.json with each heartbeat. Counts only, both.
KNOWLEDGE_STALE_S = 180
KNOWLEDGE_SPOOL_LAG_S = 600
KNOWLEDGE_STALL_S = 86400


def _knowledge_status_path():
    v = os.environ.get("RETRO_KNOWLEDGE_STATUS")
    if v:
        return os.path.expanduser(v)
    try:                    # the service's own rule (root reads the fleet user's /run/user)
        sys.path.insert(0, os.path.join(REPO, "scripts"))
        from knowledge import config as kconfig
        return str(kconfig.status_path())
    except Exception:                                        # noqa: BLE001
        import pwd
        try:
            uid = pwd.getpwnam(os.environ.get("RETRO_FLEET_USER") or "voidsstr").pw_uid
        except KeyError:
            uid = os.getuid()
        return "/run/user/%d/retro-knowledge/status.json" % uid


def _brain_knowledge_path():
    return os.path.join(os.environ.get("RETRO_CHAT_ROOT", "/tmp/retro-chat"), "brain.knowledge.json")


def _pid_alive(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return True                      # cannot judge - never signal a group
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return True
    return True


def _checkout_rev():
    rc, so, _ = _run(["git", "-C", REPO, "rev-parse", "--short=12", "HEAD"], timeout=10)
    return so if rc == 0 and so else None


def check_knowledge(path=None, now=None, brain_path=None, checkout_rev=None):
    """Is the shared knowledge service working - not merely `active`?  `down`:
    no status, a stale one, a stopped or vanished process, or chat memory
    PAUSED by fail-closed redaction.  `unknown`: unreadable, or still starting.
    `ok` otherwise - with `degraded` (shown by --quiet, never a fault) for what
    still answers but worse, and `info` when it runs older code than the checkout."""
    path = path or _knowledge_status_path()
    now = time.time() if now is None else now
    probe = "shared knowledge service (retro-knowledge)"
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"probe": probe, "state": "down",
                "detail": "no status file at %s - the service is not running" % path}
    except OSError as e:
        return {"probe": probe, "state": "unknown", "detail": "cannot read %s: %s" % (path, e)}
    except ValueError:
        return {"probe": probe, "state": "unknown", "detail": "%s is not valid JSON" % path}
    if not isinstance(st, dict) or not isinstance(st.get("ts"), (int, float)):
        return {"probe": probe, "state": "unknown", "detail": "%s has no ts" % path}
    age = now - st["ts"]
    if age > KNOWLEDGE_STALE_S:
        return {"probe": probe, "state": "down",
                "detail": "status not updated for %.0fs - the service is hung or dead" % age}
    phase = st.get("phase")
    if phase == "stopped":
        return {"probe": probe, "state": "down", "detail": "the service stopped"}
    if not _pid_alive(st.get("pid")):
        return {"probe": probe, "state": "down",
                "detail": "the service process (pid %s) is gone" % st.get("pid")}
    red = st.get("redaction") if isinstance(st.get("redaction"), dict) else {}
    if phase == "paused":
        probs = red.get("problems") if isinstance(red.get("problems"), dict) else {}
        what = ", ".join("%s %s" % kv for kv in sorted(probs.items())) or "literals not loaded"
        return {"probe": probe, "state": "down",
                "detail": "chat memory PAUSED by fail-closed redaction (%s) - fix the source, or "
                          "accept a deliberate change: retro_knowledge.py literals --accept" % what}
    if phase == "starting":
        return {"probe": probe, "state": "unknown", "detail": "starting up"}
    if phase not in ("ready", "degraded"):
        return {"probe": probe, "state": "unknown", "detail": "unknown phase %r" % (phase,)}

    why = []
    emb = st.get("embedder") if isinstance(st.get("embedder"), dict) else {}
    started = st.get("started") if isinstance(st.get("started"), (int, float)) else None
    if emb.get("state") == "unavailable":
        why.append("keyword-only search (%s)" % (emb.get("reason") or "no embedder"))
    todo = st.get("todo") if isinstance(st.get("todo"), int) else 0
    last = emb.get("last_embed_ts")
    since = last if isinstance(last, (int, float)) else started
    if emb.get("state") == "ready" and todo and since is not None and now - since > KNOWLEDGE_STALL_S:
        why.append("embedding stalled: %d chunk(s) waiting, no progress for %.0fh"
                   % (todo, (now - since) / 3600))
    sources = st.get("sources") if isinstance(st.get("sources"), dict) else {}
    for name, s in sorted(sources.items()):
        if not isinstance(s, dict) or not s.get("last_error"):
            continue
        every, ok, err_ts = s.get("every_s"), s.get("last_ok"), s.get("last_error_ts")
        if not isinstance(every, (int, float)) or every <= 0:
            continue
        if isinstance(ok, (int, float)) and isinstance(err_ts, (int, float)) and ok >= err_ts:
            continue                                          # it recovered
        failing_since = ok if isinstance(ok, (int, float)) else started
        if failing_since is not None and now - failing_since > 2 * every:
            why.append("source %s failing for %.0fs (%s)" % (name, now - failing_since, s["last_error"]))
    if st.get("home_private") is False:
        why.append("the knowledge home is NOT private (group/other access or an ACL)")
    sp = st.get("spool") if isinstance(st.get("spool"), dict) else {}
    oldest = sp.get("oldest_s")
    if isinstance(oldest, (int, float)) and oldest > KNOWLEDGE_SPOOL_LAG_S:
        why.append("%s recorded turn(s) not taken in, the oldest %.0f min ago"
                   % (sp.get("pending", "?"), oldest / 60))
    bpath = brain_path or _brain_knowledge_path()
    try:
        with open(bpath, encoding="utf-8") as fh:
            b = json.load(fh)
    except FileNotFoundError:
        b = None            # a brain without shared memory: its heartbeat probe covers it
    except (OSError, ValueError):
        b = None
        why.append("the brain's %s cannot be read" % os.path.basename(bpath))
    if isinstance(b, dict):
        if b.get("spool_failures"):
            why.append("the brain failed to record %s turn(s) (%s)"
                       % (b["spool_failures"], b.get("last_spool_error") or "?"))
        bdir, sdir = b.get("spool_dir"), sp.get("dir")
        if isinstance(bdir, str) and isinstance(sdir, str) and bdir and sdir \
                and os.path.realpath(bdir) != os.path.realpath(sdir):
            why.append("the brain records turns in %s but the service reads %s" % (bdir, sdir))
    info = None
    rev = st.get("code_rev")
    head = checkout_rev if checkout_rev is not None else _checkout_rev()
    if isinstance(rev, str) and rev and rev != "unknown" and head \
            and not head.startswith(rev) and not rev.startswith(head):
        info = ("the service runs code %s, the checkout is at %s - restart retro-knowledge "
                "to pick it up" % (rev, head))
    detail = "%s: %s docs, %s chunks, %s%% embedded, embedder %s" % (
        phase, st.get("docs", "?"), st.get("chunks", "?"), st.get("embedded_pct", "?"),
        emb.get("state", "?"))
    if why:
        detail += " - DEGRADED: " + "; ".join(why)
    return {"probe": probe, "state": "ok", "detail": detail, "degraded": bool(why), "info": info}


def probe_outputs():
    """Post-conditions.  An `active` unit is a promise; these are the evidence."""
    out = []

    # Game servers: the only honest check is the game's own query protocol, and
    # it differs per engine -- a single getstatus sweep reports false outages.
    hc = os.path.join(REPO, "scripts", "game-servers", "healthcheck.py")
    if os.path.exists(hc):
        rc, so, se = _run([sys.executable, hc], timeout=180)
        line = ""
        for ln in (so or "").splitlines():
            if "responding" in ln:
                line = ln.strip()
        ok = rc == 0 and "/" in line and line.split("/")[0].strip().isdigit() \
            and line.split("/")[0].strip() == line.split("/")[1].split()[0]
        out.append({"probe": "game servers answer their own query protocol",
                    "detail": line or "healthcheck produced no summary",
                    "state": "ok" if ok else "down"})
    else:
        out.append({"probe": "game servers", "detail": "healthcheck.py not present",
                    "state": "unknown"})

    # Dashboard: the collector is only doing its job if the file is FRESH.
    p = "/run/retro-dashboard/state.json"
    try:
        age = time.time() - os.path.getmtime(p)
        out.append({"probe": "dashboard state.json is fresh",
                    "detail": "%s, %.0fs old" % (p, age),
                    "state": "ok" if age < 300 else "down"})
    except OSError as e:
        out.append({"probe": "dashboard state.json", "detail": str(e), "state": "down"})

    # ollama: the capability gate calls this, so a dead API is a real outage
    # even though nothing on the fleet notices immediately.
    rc, so, se = _run(["curl", "-s", "--max-time", "8",
                       "http://localhost:11434/api/tags"], timeout=15)
    models = []
    if rc == 0 and so:
        try:
            models = [m.get("name") for m in json.loads(so).get("models", [])]
        except ValueError:
            pass
    out.append({"probe": "ollama API answers on :11434",
                "detail": ("models: " + ", ".join(m for m in models if m)) if models
                          else "no response",
                "state": "ok" if models else "down"})

    # The chat brain writes a heartbeat; the daemon claiming zero agents is NOT
    # a fault (the fleet is powered on demand), so judge the BRAIN, not a count.
    hb = "/tmp/retro-chat/processor.heartbeat"
    try:
        age = time.time() - os.path.getmtime(hb)
        out.append({"probe": "chat brain heartbeat",
                    "detail": "%.0fs old" % age,
                    "state": "ok" if age < 300 else "down"})
    except OSError:
        out.append({"probe": "chat brain heartbeat",
                    "detail": "no heartbeat file at %s" % hb, "state": "down"})

    # The web bridge: `active` says nothing about the token or the site.
    out.append(check_web_bridge())

    # The idea builder and its web pages (2027-01-02).
    out.append(check_idea_builder())
    out.append(check_ideas_http())

    # The shared memory: `active` says nothing about redaction pausing chat
    # memory, or the search running keyword-only.
    out.append(check_knowledge())
    return out


SYMBOL = {"ok": "  OK  ", "down": " DOWN ", "missing": "MISSING",
          "absent": "  --  ", "unknown": "  ??  ",
          "wont-survive-reboot": "REBOOT"}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true", help="only show problems")
    ap.add_argument("--json", action="store_true", dest="as_json")
    a = ap.parse_args()

    groups = [
        ("fleet services (systemd --user)",
         [check_unit(u, True, u, w) for u, w in USER_UNITS]),
        ("game servers",
         [check_docker(u, w) if mgr == "docker" else check_unit(u, True, u, w)
          for u, w, mgr in _game_units()]),
        ("host services (system units)",
         [check_unit(u, False, u, w) for u, w in SYSTEM_UNITS]),
    ]
    linger = check_linger()
    probes = probe_outputs()

    # A duty that is down, missing, or would not come back is a fault.
    # "absent" (never installed here) and "unknown" (could not ask) are not.
    faults = [r for _, rows in groups for r in rows
              if r["state"] in ("down", "missing", "wont-survive-reboot")]
    faults += [p for p in probes if p["state"] == "down"]
    if linger["state"] == "down":
        faults.append({"unit": "linger", "state": "down"})

    if a.as_json:
        print(json.dumps({"groups": [{"group": g, "rows": r} for g, r in groups],
                          "linger": linger, "probes": probes,
                          "faults": len(faults)}, indent=2))
        return 1 if faults else 0

    print("Host duties on this dev host (192.168.1.132)\n")
    for title, rows in groups:
        shown = [r for r in rows if not a.quiet or r["state"] != "ok"]
        if not shown:
            continue
        print("  %s" % title)
        for r in shown:
            print("    [%s] %-24s %-18s %s" %
                  (SYMBOL.get(r["state"], r["state"]), r["unit"],
                   "%s/%s" % (r.get("active"), r.get("enabled")), r["why"]))
            if r["state"] == "absent":
                print("             never installed on this host - not a fault")
            if r["state"] == "unknown" and r.get("detail"):
                print("             %s - not counted as a fault" % r["detail"])
            if r["state"] == "wont-survive-reboot":
                print("             RUNNING BUT NOT ENABLED - it will not come back")
        print()

    if not a.quiet or linger["state"] != "ok":
        print("  will --user services start at boot?")
        print("    [%s] linger for %s = %s" %
              (SYMBOL.get(linger["state"], "?"), linger["user"], linger["linger"]))
        if linger["state"] != "ok":
            print("             WITHOUT LINGER NO --user UNIT STARTS UNTIL A LOGIN.")
            print("             Fix: loginctl enable-linger %s" % linger["user"])
        print()

    print("  post-conditions (is it actually working, not merely active?)")
    for p in probes:
        if a.quiet and p["state"] == "ok" and not p.get("degraded") and not p.get("info"):
            continue
        print("    [%s] %-42s %s" % (SYMBOL.get(p["state"], "?"),
                                     p["probe"], p["detail"]))
        if p.get("info"):
            print("             note: %s" % p["info"])
    print()

    if faults:
        print("  %d FAULT(S) - the host is not fully back." % len(faults))
        return 1
    print("  ALL HOST DUTIES UP, and every one is set to return after a reboot.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
