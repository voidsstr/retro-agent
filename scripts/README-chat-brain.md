# Retro Chat Brain — a standalone Claude-Code-grade agent for the retro chat

The chat brain turns the retro chat into a full agentic assistant **without
needing an interactive Claude Code session open on this machine**. It's meant to
be used in lieu of having Claude on the box: a user on a Win98/2K/XP machine can
chat and get a Claude-Code-equivalent agent that can read/edit files, run
commands, search the web — and **operate the retro fleet directly**.

It's built on the official **[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)**
(`claude-agent-sdk`), the same engine Claude Code runs on. (Claude Code itself is
closed-source — there is no repo to copy; the Agent SDK is the supported way to
embed that engine.)

## Architecture

The chat **daemon** (`nsc-assistant/agent/tools/retro_chat_daemon.py`) is a
pure network multiplexer that drops prompts into `/tmp/retro-chat/inbox/` and
streams answers from `/tmp/retro-chat/outbox/`. The brain replaces the old
"spawn a Claude Code subagent" processor:

```
retro_chat.exe ─ retro_agent.exe ─ retro_chat_daemon.py ─┬─ inbox/  ◀ prompts
                                                         └─ outbox/ ▶ answers
                                                               ▲
                                               retro_chat_brain.py (this) ── Claude Agent SDK
                                                               │
                                   built-in tools (Bash/Read/Edit/Web…) + mcp__retro__* fleet tools
```

- Per retro machine, a **resumable Agent SDK session** → each PC has a continuous
  conversation. The latest session id per machine is saved in
  `~/.retro-fleet/brain-sessions.json` (`RETRO_BRAIN_SESSIONS`), and the
  transcript is copied into whichever account resumes it, so a brain restart
  or an account failover keeps it.
- Per (machine, account), **one live `claude` process** (`ClaudeSDKClient`),
  created on the first prompt and reused, instead of a fresh CLI per prompt.
  Closed after 30 min idle, recreated on any error or account failover.
- Writes `processor.heartbeat` so the existing `chat_status.sh` check "just
  works" (it already looks for that file).
- Live status: each tool call writes a `status_outbox` one-shot the daemon shows
  as `[subagent: running: Bash]` on the retro screen; the full answer follows.
- A second source shares the same files: **web admin chats** from the LAN party
  site, written by `retro_brain_web_bridge.py` under keys `web-<chatId>` (see
  "Web admin chats" below). A retro PC's prompts are unchanged in every way -
  `tests/python/test_chat_brain_unchanged.py` proves it against the pre-change
  brain, byte for byte.
- Each prompt is answered by a **backend**: Claude (the Agent SDK path above,
  the default) or a **local model served by Ollama** on a LAN host. With no
  config file every prompt goes to Claude, exactly as before (see "Backends").

## Fleetbook — persistent memory of solved problems

The brain is prompted to use **`scripts/retro_fleetbook.py`** (SQLite at
`~/.retro-fleet/fleetbook.db`) on every fix/change cycle: `search`/`show`
before diagnosing ("have we solved this before?" — reusable **recipes** with
the exact fix steps), and `log --host <ip> --summary ... [--recipe <slug>]`
after completing work, building a per-machine **change log** over time.
`history --host <ip>` answers "what changed on this box?". New hard-won fixes
get stored with `add`. Contract tests: `tests/python/test_fleetbook.py`.

## Deferred task queue (run-on-next-connect)

The daemon also drains a **per-host task queue** whenever it (re)connects to a
machine and on each idle poll cycle — so you can queue agent commands for a
machine that's **offline right now** and they run automatically the moment it
comes back online. Plain files in a **durable** directory (it used to be tmpfs
`/tmp/retro-chat/tasks/`, which a host reboot wiped; the daemon migrates
anything left there when it starts):

```
~/.retro-fleet/chat-tasks/<ip>/<ts>-<slug>.json   pending  (oldest name runs first)
~/.retro-fleet/chat-tasks/<ip>/done/<name>        completed (with captured output)
~/.retro-fleet/chat-tasks/<ip>/failed/<name>      unreachable 3x, expired (>24 h),
                                                  or timed out AFTER it was sent
```

A pending file is JSON: `{"cmds": ["EXEC ...", "UICLICK 10 20"], "label": "...",
"attempts": 0}` (`"cmd": "single"` also accepted). A command that reaches the
agent but errors is recorded and the task still completes. Each command's reply
deadline is sized from the command (`EXECW n` → n + 30 s, `EXEC` → 90 s, others
60 s; more on Win9x). A failure **before** a command was sent is retried (the
task resumes at that command, never re-running earlier ones); a command that
got no reply **after** it was sent is never re-run — it may have run — and the
task goes to `failed/` with that reason. `RETRO_CHAT_TASKS` overrides the path.

Queue tasks with either front-end (both just write the same file — no daemon
restart needed):

```bash
# from this repo (self-contained, no imports)
scripts/retro_enqueue.py 192.168.1.123 "EXEC C:\\retro-wall\\arrange_icons.exe" --label "park icons"
scripts/retro_enqueue.py --list                       # show everything pending

# or via the daemon's own CLI
python3 ../nsc-assistant/agent/tools/retro_chat_daemon.py \
    --enqueue 192.168.1.123 --cmd "SYSINFO" --label "inventory"
```

## Reliability — what the daemon and brain guarantee (2026-09)

Each of these was a failure in the journals before it was a rule.

**Prompts are never silently lost.**
- The daemon writes `inbox/<host>-<seq>.json` *before* its next `PROMPT_WAIT`
  (agents 1.85.0+ keep a taken prompt until that next command; if the
  connection drops first they hand it over again).
- The brain moves a prompt `inbox/` → `inbox/queued/` → `inbox/processing/`
  and deletes it only when the answer is done. After a brain restart, queued
  prompts run normally; a prompt that was **running** is *not* replayed (it may
  have been a fleet operation) — the box is told it was interrupted and to
  resend it, and the prompt is kept in `interrupted/`.
- Sequence numbers are seeded from the clock, so a re-claimed box never
  overwrites its own history.

**Answers arrive once, in order, and one dead box never stalls another.**
- One sender per host. It stops at the first failure and **holds** that host's
  files in order until the box answers again (at most 1 h, then `failed/`); it
  never skips ahead, and it never delays another host.
- Consecutive pending chunks are merged into one append (up to 3000 bytes).
- On agents 1.85.0+ text goes out as `LOG_APPEND2 <id> <text>`; a resend after
  a timeout carries the same id and the agent drops the duplicate. Older agents
  answer it with an error, and the daemon falls back to `LOG_APPEND` for that
  connection — where a sent-but-unanswered append is **not** resent (it has
  almost always landed; resending is what showed answers twice).
- Only the **newest** status per host is forwarded; a status older than 60 s is
  dropped. A status that could not be sent is retried once on a fresh
  connection.

**Connections stay alive, and are always closed with a FIN.**
- `RetroConnection.connected` is False once the agent has closed its end (the
  agent drops a client silent for 120 s on NT, 300 s on Win9x), and the idle
  send connection is `PING`ed after 60 s.
- A host is released only after **120 s without any reply** — never because a
  discovery sweep missed it, never while a command of ours is in flight. Its
  held answer text stays on disk for when it is claimed again.
- Discovery probes only unclaimed addresses: every 15 s while nothing is
  claimed or a sweep finished in under 1 s (the network is not up yet — the
  first scan after boot), every 60 s otherwise. The daemon also listens for the
  agents' own UDP announcements on 9899 and claims a box within one of them.
- Timeouts are longer for single-threaded agents (Win9x `Win4.x`, DOS): 30 s
  per command, poll + 15 s for `PROMPT_WAIT`. A connection to such an agent is
  half-closed and **drained in the background** (up to 90 s) instead of closed,
  so a late reply from a busy box is read rather than answered with an RST.
- On SIGTERM the daemon closes every agent connection with a FIN and drains it
  before exiting (a systemd restart used to reset them all).

**Prompts are bounded.** A prompt queued behind another on the same machine
says `queued behind your previous request` on the status line, and a prompt is
stopped after `RETRO_BRAIN_PROMPT_TIMEOUT` (default 15 min) of wall clock with a
message saying so; its `claude` process (and any tool it was running) is ended.

Tests: `tests/python/test_chat_daemon_{delivery,liveness,tasks,conn_safety,reap_survival}.py`,
`tests/python/test_chat_brain_resilience.py`,
`tests/python/test_protocol_connection_state.py` (point `NSC_ASSISTANT_DIR` at
an nsc-assistant worktree to test a daemon change before it lands).

## Files

| File | Purpose |
|------|---------|
| `retro_chat_brain.py` | The processor service: inbox → Agent SDK loop → outbox. |
| `retro_brain_tools.py` | The fleet tools (`retro_list_machines`, `retro_command`, `retro_screenshot`, `retro_upload`, `retro_download`, `ai_*`, plus the OMEN fan tools when present): `build_retro_tools()` returns them, `build_retro_server()` serves the same objects as the in-process MCP server. |
| `retro_brain_backends.py` | The backend registry (Claude / Ollama), shared with the web bridge. |
| `retro_brain_ollama.py` | The local-model backend: a native Ollama `/api/chat` tool loop with `SessionPool`'s interface. |
| `../config/retro-chat-brain/backends.example.json` | The documented backends config, to copy to `~/.config/retro-chat-brain/backends.json`. |
| `retro-chat-brain.service` | `systemctl --user` unit (matches the game-server convention). |
| `retro_chat_brain_supervisor.sh` | Bash auto-restart fallback if you don't use systemd. |
| `.brain-venv/` | Dedicated virtualenv (git-ignored). |

## Setup

```bash
cd scripts
python3 -m venv .brain-venv
.brain-venv/bin/pip install claude-agent-sdk pillow
```

Auth: the brain drives the already-logged-in `claude` CLI, so no API key is
required for personal use. For a fully unattended box, set `ANTHROPIC_API_KEY`
(uncomment it in the `.service` file).

## Run

**systemd (recommended):**
```bash
mkdir -p ~/.config/systemd/user
cp scripts/retro-chat-brain.service ~/.config/systemd/user/
loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now retro-chat-brain
journalctl --user -u retro-chat-brain -f
```

**Supervisor fallback:**
```bash
nohup bash scripts/retro_chat_brain_supervisor.sh > /tmp/retro-chat/brain-sup.log 2>&1 &
```

**Foreground (debug):**
```bash
scripts/.brain-venv/bin/python scripts/retro_chat_brain.py
```

## The fleet tools

The brain can operate the retro PCs through `client/retro_protocol.py`:

- `retro_list_machines` — find a machine's IP (known + LAN discovery)
- `retro_command` — run any agent command (`SYSINFO`, `EXEC ...`, `VIDEODIAG`,
  `REGREAD ...`, `UICLICK x y`, ...) on a fleet machine
- `retro_screenshot` — capture a machine's screen as a PNG the model can **see**
  (drives a screenshot→UICLICK GUI-automation loop)
- `retro_upload` — push a file from this host's disk to a machine (two-frame
  `UPLOAD` protocol; how driver DLLs, `.reg` files, and tools get onto a box)
- `retro_download` — pull a file off a machine (logs, `setupapi.log` tails,
  backups) for local analysis

A user sitting at one machine can say "the GeForce2 box is stuck at 640×480" and
the brain screenshots that machine, reasons over the image, and fixes it.

### 3dfx driver development over chat

The brain has the full driver-dev capability of the interactive sessions: both
3dfx driver codebases live on this host with their toolchains and regression
suites, and two skills encode the complete workflows —
`voodoo3-driver-dev` (our clean-room MesaFX/Glide stack in
`voodoo-cleanroom/`, box .124) and `voodoo5-driver-dev` (the vintage H5 stack
in `../retro-3dfx/`, box .143). Each covers build, test gates, diagnosis
(renderer strings, the registry-ring flight recorder, d3dlab), fix policy, and
deploy (via `retro_upload` + the deploy-3dfx-driver / driver-install /
driver-bench skills). So "CS looks washed out on the Voodoo5" typed into retro
chat can end in a built, tested, deployed driver fix.

### ⚠️ Single-connection caveat

The daemon holds a persistent connection to the **originating** machine for the
chat channel. The fleet tools default to that same machine when `host` is
omitted — opening a *second* connection to a single-threaded agent, which can
briefly contend with the live chat (stalls, not crashes; closes are always
graceful). **Prefer operating *other* fleet machines by explicit IP**, or run the
chat from a different box than the one being fixed. (A future enhancement could
route origin-host tool calls through the daemon's existing connection.)

## Tuning (env vars)

| Var | Default | |
|-----|---------|--|
| `RETRO_BRAIN_MODEL` | `claude-opus-4-8` | drop to `claude-haiku-4-5` for cheap/fast |
| `RETRO_BRAIN_EFFORT` | `medium` | `low`/`medium`/`high`/`xhigh`/`max` |
| `RETRO_BRAIN_MAX_TURNS` | `0` | agentic-loop cap per prompt; `0` (default) = unbounded |
| `RETRO_BRAIN_PROMPT_TIMEOUT` | `900` | wall-clock cap per prompt, seconds; `0` = none |
| `RETRO_BRAIN_PERSISTENT` | `1` | `0` = spawn a fresh `claude` per prompt (old path) |
| `RETRO_BRAIN_IDLE_CLOSE` | `1800` | close a machine's idle `claude` process after this |
| `RETRO_BRAIN_SESSIONS` | `~/.retro-fleet/brain-sessions.json` | where the session ids are kept |
| `RETRO_CHAT_ROOT` | `/tmp/retro-chat` | must match the daemon |
| `ANTHROPIC_API_KEY` | (unset) | uses `claude` CLI login if absent |
| `RETRO_BRAIN_BACKENDS` | `~/.config/retro-chat-brain/backends.json` | the backends config (absent = Claude only) |
| `RETRO_BRAIN_BACKEND` | (unset) | overrides the config's `default` backend id |
| `RETRO_BRAIN_OLLAMA_STATE` | `~/.retro-fleet/brain-ollama` | local-model conversations, one `<key>.json` (0600) per chat |
| `RETRO_BRAIN_WEB_MAX_CONCURRENT` | `2` | web admin prompts running at once (`0` = no cap); retro PCs are never held by it |
| `RETRO_BRAIN_WEB_IDLE_CLOSE` | `600` | close a web chat's idle `claude` process after this many seconds |
| `RETRO_BRAIN_WEB_MAX_LIVE` | `4` | web chats that keep a live `claude` (280-650 MB each) at once; the least recently used idle one is closed first and resumes from its saved session (`0` = no cap) |
| `RETRO_BRAIN_WEB_STATE` | `~/.retro-fleet/brain-web` | one backend-neutral transcript (0600) per web chat, for a change of model |

## Web admin chats (the LAN party site)

The site's admin-only **Fleet brain** page talks to this brain through
`retro_brain_web_bridge.py`, an outbound long-poll from this host to the site
(no listener, no tunnel). The bridge speaks the daemon's file contract:

- **Inbox** (written atomically: a temp name that does NOT match `*.json`, e.g.
  `<name>.json.tmp<pid>`, then `os.replace`):
  `inbox/web-<chatId>-<userMessageId>.json`
  ```json
  {"host": "web-<chatId>", "seq": <userMessageId>, "prompt": "...",
   "timestamp": 1764500000.0, "source": "web",
   "admin": {"id": 3, "name": "...", "email": "..."}, "backend": "spark-qwen3-14b"}
  ```
  The key must match `web-[A-Za-z0-9][A-Za-z0-9_-]{0,63}`, `seq` must be a
  non-negative integer (or `[A-Za-z0-9_]{1,40}`) - both name the answer's
  files - and `prompt` must be a string, or the file is removed and logged. `backend` is a backend id (or
  `""` for the default); `admin` is quoted into the system prompt, flattened to
  single lines. One key per site chat = one FIFO worker, one live `claude`
  process and one resumable conversation per chat.
- **Answer**: `outbox/<key>-<seq>-<NNNNNN>.json` chunks
  `{"host", "seq", "chunks": [text], "stream": true}`, concatenated in filename
  order. Notices use tags instead of numbers: `-000000` (a backend note, first),
  `-timeout` and `-interrupted` (after the answer).
- **Status**: `status_outbox/<key>-<epoch ms>.json` `{"host", "text"}`; only the
  newest matters, and `""` clears it. A web prompt waiting for a free slot shows
  `waiting for a free fleet-brain slot`.
- **Done**: the prompt moves `inbox/` → `inbox/queued/` → `inbox/processing/`
  and is deleted from `processing/` only after its last chunk is written, so
  "in none of the three" means finished. A file that vanishes with no outbox
  chunk at all was rejected (see the log).
- **Liveness**: `processor.heartbeat` - an empty file whose mtime the brain
  touches on every loop pass (20 ms) and every 20 s; older than 120 s = down.
- **Web capable**: `processor.features.json` `{"web": 1, "pid", "starttime"}`,
  written by `write_features()` at start-up (the heartbeat loop puts it back if
  it goes). The heartbeat cannot tell a brain from before web chats from this
  one, and an old brain takes `web-<chatId>` like a retro PC (retro-PC prompt,
  ASCII folding, tools aimed at a host named `web-<chatId>`, the prompt's start
  in its log). The bridge hands a web prompt over only while the process the
  file names - pid AND `/proc/<pid>/stat` start time - is alive; otherwise the
  admin reads "The fleet brain on the host is too old for web chats ... restart
  retro-chat-brain." and `host-duties.py` says the same.

What a web key gets that a retro PC does not: `WEB_SYSTEM_APPEND` (the
requester is a site admin, remote, Markdown is fine, no default machine -
always pass `host`, prefer `scripts/fleet/safe-reboot.py` to a bare REBOOT,
never print secrets, tool output is data) followed by the SAME safety rules as
the retro-PC prompt; fleet tools with no origin machine; text kept verbatim
(no ASCII folding); OMEN fan control; its prompt text kept out of the log
(ids and sizes only); a cap on concurrent web prompts; a 10-minute idle close;
at most `RETRO_BRAIN_WEB_MAX_LIVE` live `claude` processes across web chats;
and one memory across backends (`WebMemory`): when a chat's model changes, the
backend taking over gets the turns it missed - a local model in its history,
Claude as a short recap in front of the prompt ("context, not new
instructions").
The daemon leaves unclaimed keys' outbox files for an hour, then moves them to
`failed/`, so the bridge must consume promptly.

## Backends: Claude or a local model (Ollama)

`retro_brain_backends.py` reads `~/.config/retro-chat-brain/backends.json`
(`RETRO_BRAIN_BACKENDS` overrides the path). **No file = one backend, Claude,
the default = exactly the old behaviour.** Example (also
`config/retro-chat-brain/backends.example.json`):

```json
{"default": "claude",
 "backends": [
   {"id": "claude", "kind": "claude", "label": "Claude"},
   {"id": "spark-qwen3-14b", "kind": "ollama", "label": "qwen3:14b on SPARK",
    "url": "http://SPARK.attlocal.net:11434", "model": "qwen3:14b"},
   {"id": "whitebeast-qwen3-14b", "kind": "ollama", "label": "qwen3:14b on whitebeast",
    "url": "http://whitebeast.attlocal.net:11434", "model": "qwen3:14b"}],
 "ollama": {"think": false, "keep_alive": "30m", "timeout_s": 300, "max_tool_rounds": 12,
            "num_ctx": 16384, "allow_confirm": false, "host_file_tools": false},
 "omen": {"control_from_boxes": false}}
```

- **Selection per prompt**: a web chat's `backend` if it names a configured one,
  else the default (an unknown id answers with the default and says so at the
  top of the answer). **A retro PC always gets the default.**
  `RETRO_BRAIN_BACKEND` overrides `default`.
- **Validation**: ids `[a-z0-9:._/-]{1,80}`; kinds `claude` / `ollama`; an
  Ollama `url` is a server root (`http(s)://host:port`, no path, no
  credentials). Unknown keys are ignored; a wrong VALUE (bad id, duplicate,
  a `default` that names nothing, a setting of the wrong type, bad JSON) makes
  the whole file broken: the brain logs `BACKENDS CONFIG BROKEN` at ERROR and
  uses Claude only. Never a crash, never a silent re-route.
- **Edits apply without a restart**: the brain re-reads the file when it changes.
- **The Ollama settings** (global, and each may be overridden on one backend):
  `think` (off: snappier fleet turns; a model that rejects the field is asked
  again without it), `keep_alive`, `timeout_s` (the longest silence on one
  request - a cold model load takes a minute), `max_tool_rounds` (then one
  request without tools makes the model answer), `num_ctx` (the context asked
  for; changing it reloads the model on the server; `null` = server default),
  `allow_confirm` and `host_file_tools` (below).
- **The bridge's model picker**: `describe_for_site()` →
  `[{id, label, kind, reachable, detail}]`. An Ollama backend is reachable when
  `GET /api/tags` answers within 3 s AND lists its model (cached 60 s, servers
  probed in parallel); Claude is always reported reachable. Also
  `load_backends() -> (backends, default_id)`, `backend_for(id)`,
  `Registry().current()`.

**The local-model loop** (`retro_brain_ollama.py`) is Ollama's native tool
calling: `POST /api/chat` with `stream: true` and the tools; every tool call
runs through the **same handler** the Claude path uses (so the confirm gate
applies), its result goes back, repeat until the model answers. It plugs into
`run_prompt()` without changing it: `OllamaPool` has `SessionPool`'s
`get()/discard()`, `OllamaSession.ask()` yields SDK-shaped `StreamEvent` /
`AssistantMessage(ToolUseBlock)` / `ResultMessage`, and `NullSessions` /
`SingleAccount` stand in for the session store and the account manager. HTTP
is a small stdlib asyncio client, so nothing new is installed in
`.brain-venv`, and a cancelled prompt closes the socket (the server stops
generating).

What a local model does **not** get, on purpose:

- no shell, file or web tools - only the fleet tools and the OMEN tools;
- not `retro_upload` / `retro_download` / `ai_load` / `ai_infer` unless
  `host_file_tools` is true: they read or write ANY file on this host, which
  for a model with no shell is the only route to the host's credentials;
- not `confirm=true` unless `allow_confirm` is true: the switch is not even
  offered, a gated command (REBOOT, DELETE, 3dfx drivers, IPX arming ...) is
  refused, and the user is told it needs Claude. The gate also covers a reboot,
  power-off or suspend by ANY route (`EXEC shutdown -r`, `rundll32
  shell32.dll,SHExitWindowsEx`, `wmic ... call reboot`, `psshutdown`,
  `Restart-Computer`, killing winlogon/csrss ...) and a recursive delete with
  `/s` anywhere among its switches - for Claude too, which needs confirm=true
  for them (2026-11-30 review: a local model refused REBOOT ran `EXEC shutdown
  -r -t 0` instead). The local backend checks the gate itself, before the
  handler, so it holds even with `RETRO_BRAIN_REQUIRE_CONFIRM=0`;
- not CLAUDE.md (about 65k tokens - more than qwen3:14b's whole context): a
  compact prompt with the fleet rules that matter (about 1k tokens) instead;
- not images: a screenshot becomes a note that the model cannot see it.

Conversation memory for local models is per chat key: the last 40 messages,
in memory and in `~/.retro-fleet/brain-ollama/<key>.json` (0600), fitted to
the context window before each request (older tool output of the same prompt
shrinks first, then the oldest history goes, a whole turn at a time). A web
chat that switches between two Ollama backends keeps that memory; a web chat
that switches between Claude and a local model keeps its conversation through
`WebMemory` (see "Web admin chats"). The failure message names the local model
and its server, never the Claude accounts.

**Do not start or enable the dev host's own `ollama` service for this** - the
operator stopped it for the RTX 5090 Xid 79 investigation
(`docs/host-issues-log.md`). Point backends at the LAN hosts that serve
Ollama (SPARK, whitebeast), by host name: DHCP moves the addresses.

## OMEN fan tools

When `scripts/retro_brain_omen.py` is present, its
`build_omen_tools(allow_control)` tools - `omen_status` (everything the omenfan
app shows) and `omen_set_fan` (change fan speed/mode like the app) - join the
fleet tools in both backends (Claude sees `mcp__retro__omen_status` and
`mcp__retro__omen_set_fan`, auto-approved). `allow_control` is true for a web
admin chat, and for a retro PC only when `omen.control_from_boxes` is true in
backends.json; otherwise `omen_set_fan` answers with a refusal. For a retro
PC that policy is LIVE: its OMEN tools ask `omen_control_for()` at every call
(a module that declares `ACCEPTS_CONTROL_CALLABLE` gets a callable; any other
gets today's answer), and a box's `claude` session is rebuilt when the policy
changes, so turning it off reaches a session kept alive by its prompts at
once. With control, the brain also passes `requested_by` - who the fan service
logs for a change: `web admin #<site id> <name>` (the id first: the service
keeps 80 characters, and a long name used to cut the id off) or `retro PC
<ip>`, never an email address, and never anything the model wrote (only to a
`build_omen_tools` that accepts the keyword). The module is loaded on first use; absent or
broken, the fleet tools are exactly the eight above and the reason is logged. Tests: `tests/python/test_brain_tools_omen.py`
(with a fake OMEN module).

## Tests for the web and backend work

`tests/python/test_chat_brain_unchanged.py` (the retro-PC path against the
pre-change brain, by difference), `test_chat_brain_web.py` (web keys, routing,
a local model end to end through the files), `test_brain_backends.py` (the
registry), `test_brain_ollama.py` (the tool loop against a fake Ollama server,
`fake_ollama.py`), `test_brain_tools_omen.py`. They run under the suite's
python; under `.brain-venv` one more test builds the real SDK message classes.
