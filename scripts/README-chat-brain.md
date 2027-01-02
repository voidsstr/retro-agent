# Retro Chat Brain — a standalone Claude-Code-grade agent for the retro chat

The chat brain turns the retro chat into a full agentic assistant **without
needing an interactive Claude Code session open on this machine**. It's meant to
be used in lieu of having Claude on the box: a user on a Win98/2K/XP machine can
chat and get a Claude-Code-equivalent agent that can read/edit files, run
commands, search the web — and **operate the retro fleet directly**. That is
what a prompt answered by **Claude** gets. With a **local model as the default**
(the live setup since 2026-12-01: DeepSeek on SPARK), a retro PC's prompts go to
that model instead, which has the fleet tools only - see "What a local default
means for a retro-PC user" under "Backends".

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
  conversation with Claude. The latest session id per machine is saved in
  `~/.retro-fleet/brain-sessions.json` (`RETRO_BRAIN_SESSIONS`), and the
  transcript is copied into whichever account resumes it, so a brain restart
  or an account failover keeps it. (With a local default, a box's ongoing
  conversation is the local model's history in `~/.retro-fleet/brain-ollama/`;
  its Claude session is used only for the turns Claude answers - the
  fallback - and is handed the turns it missed: see "Backends".)
- Per (machine, account), **one live `claude` process** (`ClaudeSDKClient`),
  created on the first prompt and reused, instead of a fresh CLI per prompt.
  Closed after 30 min idle, recreated on any error or account failover.
- Writes `processor.heartbeat` so the existing `chat_status.sh` check "just
  works" (it already looks for that file).
- Live status: each tool call writes a `status_outbox` one-shot the daemon shows
  as `[subagent: running: Bash]` on the retro screen; the full answer follows.
- A second source shares the same files: **web admin chats** from the LAN party
  site, written by `retro_brain_web_bridge.py` under keys `web-<chatId>` (see
  "Web admin chats" below). With no `backends.json`, or one whose default is
  Claude, a retro PC's prompts are unchanged in every way -
  `tests/python/test_chat_brain_unchanged.py` proves it against the pre-change
  brain, byte for byte. With a local default they are NOT: a retro PC then
  talks to the local model (fleet tools only, no shell, no confirms - "What a
  local default means for a retro-PC user" under "Backends").
- Each prompt is answered by a **backend**: Claude (the Agent SDK path above)
  or a **local model** on a LAN host - served by **Ollama**, or by an
  **OpenAI-compatible** server such as llama.cpp's llama-server. With no config
  file every prompt goes to Claude, exactly as before. The live setup
  (2026-12-01) makes **DeepSeek V4.1 Flash on SPARK the default, with an
  automatic fallback to Claude** (see "Backends"). The site's Chat tab switches
  a web chat between **SPARK | RTX 5090 (a model picker) | Claude**: backends
  carry a group, and an Ollama entry with `"models": "auto"` offers its
  server's tool-capable models, listed live (see "Groups and the RTX 5090's
  models" under "Backends").

## Fleetbook — persistent memory of solved problems

The brain is prompted to use **`scripts/retro_fleetbook.py`** (SQLite at
`~/.retro-fleet/fleetbook.db`) on every fix/change cycle: `search`/`show`
before diagnosing ("have we solved this before?" — reusable **recipes** with
the exact fix steps), and `log --host <ip> --summary ... [--recipe <slug>]`
after completing work, building a per-machine **change log** over time.
`history --host <ip>` answers "what changed on this box?". New hard-won fixes
get stored with `add`. Contract tests: `tests/python/test_fleetbook.py`.

## Shared memory — every chat knows what every other chat learned (2026-12-15)

One memory is shared by **every** retro PC chat and every web admin chat: the
`retro-knowledge` service keeps each turn, `/remember` note and machine digest,
plus the fleet records, the host and the code of the indexed repositories, and
searches them (keyword + CPU embeddings). The full operator doc and runbook is
[`README-knowledge.md`](README-knowledge.md); the contract is
[`knowledge/DESIGN.md`](knowledge/DESIGN.md). What the brain does with it:

* **Capture** - every prompt leaves ONE turn record in the knowledge spool,
  however it ends (`ok`, `error`, `timeout`, `cancelled` by `/stop`): the prompt,
  only what the MODEL said (never the brain's own notices), the tools it ran
  with clipped inputs and results, the backend and its label. `/btw` side
  questions are recorded too (`btw: true`). Writing is one small atomic file;
  a failure is counted, never raised.
* **Retrieval**, per prompt, with the raw prompt (never the recap): Claude gets
  refs and labels through a `UserPromptSubmit` hook (only refs its conversation
  has not had yet; `/new` and a new session id start the set again); a local
  model gets a framed text block in front of the user message, with the system
  prompt byte-identical so the prefix cache holds, plus the primer (one line per
  box) in its system prompt; `/btw` gets a block in its tool-less system prompt.
  Web chats search as `admin`, retro PCs as `all`.
* **Tools** for both backends: `knowledge_search`, `knowledge_get`,
  `knowledge_remember`. Audience and caller come from the chat's key, never from
  the model's arguments.
* **Commands**, for retro PCs and web chats, answered at once beside a running
  request: `/remember <fact>`, `/recall <words>`, `/forget <ref>|last`.
  (`/btw`, `/stop`, `/new` stay retro-only - the site has its own.)
* **Guard**: a retro PC's chat is refused the store's files, its runtime
  directory and the operator CLI (`protect_knowledge`). A speed bump, not a
  boundary: a Claude-backed chat has a shell (README-knowledge.md, "Honest
  limits").
* **Never costs an answer**: the service dead or hung, the answer is
  byte-identical to the no-knowledge path and the turn waits in the spool
  (`tests/python/test_chat_brain_knowledge.py`).
* **Switches**: `RETRO_BRAIN_KNOWLEDGE=0`, or `"knowledge": {"capture": false}` /
  `{"inject": false}` in `backends.json` (re-read per prompt). Counts only (never
  text) in `$RETRO_CHAT_ROOT/brain.knowledge.json`, rewritten by the heartbeat.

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
- Discovery probes only unclaimed addresses: every 15 s while nothing on the
  /24 is claimed or a sweep finished in under 1 s (the network is not up yet —
  the first scan after boot), every 60 s otherwise. The daemon also listens for the
  agents' own UDP announcements on 9899 and claims a box within one of them.
  Boxes outside the /24 are listed by address (see "Hosts outside
  192.168.1.0/24" below).
- Timeouts are longer for single-threaded agents (Win9x `Win4.x`, DOS): 30 s
  per command, poll + 15 s for `PROMPT_WAIT`. A connection to such an agent is
  half-closed and **drained in the background** (up to 90 s) instead of closed,
  so a late reply from a busy box is read rather than answered with an RST.
- On SIGTERM the daemon closes every agent connection with a FIN and drains it
  before exiting (a systemd restart used to reset them all).

**A host reboot loses nothing (2026-12-15).** `/tmp` is tmpfs on this host,
and `/tmp/retro-chat` holds the queued prompts, the running one and the answers
held for a box that is off - so a reboot used to wipe them all. It is now a
**symlink to `~/.retro-fleet/chat`** (`scripts/install-chat-durable-root.sh`,
idempotent: stops the three chat units, moves the live state, links, starts
them). Every tool keeps the `/tmp/retro-chat` path. The link comes back at boot
from `~/.config/user-tmpfiles.d/retro-chat.conf` (the user manager runs it
before `basic.target`, so before the chat services; linger starts that manager
at boot), and the brain re-creates it if missing and refreshes its timestamps
on every heartbeat, so the 10-day `/tmp` age cleanup cannot take it. If the
root is a plain directory the brain logs `CHAT STATE IS NOT DURABLE` and never
moves it itself. After the reboot: a queued prompt runs; the one that was
running gets the "interrupted - send it again" notice; held answers go out when
the box is claimed again; the agents (1.85.0+) hand back a prompt the daemon
took but never confirmed. Test: `test_chat_brain_resilience.py` (`chat_root`).

**Chat commands from a retro PC (retro_chat 0.18.0, 2026-12-15).** Modelled on
Claude Code's. The client runs `/help`, `/clear`, `/model`, `/status` and `/quit`
(`/exit`) itself (the old `:` names still work), and sends three to the brain as
ordinary prompts, which `chat_command()` recognises (retro hosts only; web chats
keep their own rules):
- `/btw <question>` is answered **at once, beside the running request** - never
  queued. It runs on a **fork** of the box's session (`fork_session=True`), with
  no tools and one turn, so it knows the conversation but never enters it. The
  answer arrives as `[btw] ...`. Cap: `RETRO_BRAIN_BTW_TIMEOUT` (180 s).
- `/stop` (or **Esc** on an empty line) cancels the running request. It is the
  same cancellation the 2 h cap uses, so the claude process and its tools end.
  Prompts already queued still run, and the stopped one is not replayed.
- `/new` runs in order with the other prompts. The box's session id,
  persistent claude process and hand-over memory are dropped, so the next
  prompt starts fresh.
The client also completes a `/command` with **Tab** and draws its text in the
fleet theme's phosphor green. Tests: `tests/python/test_chat_brain_commands.py`,
`tests/python/test_retro_chat_slash.py`.

**Prompts are bounded.** A prompt queued behind another on the same machine
says `queued behind your previous request` on the status line, and a prompt is
stopped after `RETRO_BRAIN_PROMPT_TIMEOUT` (default 2 h) of wall clock with a
message saying so; its `claude` process (and any tool it was running) is ended.

Tests: `tests/python/test_chat_daemon_{delivery,liveness,tasks,conn_safety,reap_survival,extra_hosts}.py`,
`tests/python/test_chat_brain_resilience.py`,
`tests/python/test_protocol_connection_state.py` (point `NSC_ASSISTANT_DIR` at
an nsc-assistant worktree to test a daemon change before it lands).

## Hosts outside 192.168.1.0/24 (the daemon's extra hosts, 2026-12-02)

The daemon finds boxes two ways: by sweeping `192.168.1.1-254`, and by hearing
the agents' UDP announcements on 9899. Neither reaches a box behind a routed
hop, because a broadcast never crosses a subnet route. A box somewhere else
must therefore be **listed by address**. The first such box is the office
ML350 `192.168.4.138`, which sits behind the operator's Mac
([`office-bridge`](office-bridge/README.md), a Tailscale `/32` subnet route).

```bash
echo '192.168.4.138   # NSC-C575328353D, office ML350 via office-bridge' >> ~/.retro-fleet/extra-hosts.txt
```

- **The list** is `~/.retro-fleet/extra-hosts.txt`, plus `RETRO_CHAT_EXTRA_HOSTS`
  from the daemon's environment (comma- or whitespace-separated). Set
  `RETRO_CHAT_EXTRA_HOSTS_FILE` to use another file. The file takes one IPv4
  address per line, with `#` comments and blank lines allowed.
- **Only IPv4 literals are accepted.** The daemon keys its queues, inbox files
  and state by the address string. A name, an IPv6 address, a CIDR or a
  leading zero is ignored, with one warning per entry, and the daemon never
  stops for it. A duplicate is probed once, and an address inside the /24 is
  left to the normal sweep. A missing file means no extra hosts and logs
  nothing.
- **No restart is needed.** The daemon stats the file on every sweep and
  re-reads it when it changes. The effective list is logged at startup (when
  there is one) and on every change.
- **Probing:** every sweep starts one background probe per unclaimed extra
  host, with a 12 s timeout (`EXTRA_PROBE_TIMEOUT_S`, against 8 s on the LAN).
  The path is long: tailnet → the Mac's userspace netstack → wifi extender →
  XP. A claimed extra host's wait and send connections get the same 12 s
  (`connect_timeout()`; LAN boxes keep 10 s). The probe runs outside the /24
  sweep, so a refusing or hung extra host never delays a LAN claim. It also
  never changes the sweep time that the "is the network up?" guard reads.
  While one probe of a host is in flight, no second one starts.
- **The LAN's rescan cadence ignores extra hosts.** "Every 15 s while nothing
  is claimed" means nothing on the /24. With only the office box claimed and
  every LAN box off, which is the fleet's resting state, the sweep still runs
  every 15 s, not 60 s. The sweep is how a box whose broadcast never arrives
  gets claimed.
- **Offline is normal for these boxes.** An absent extra host is simply
  unclaimed and is probed again on the next sweep. Nothing is logged per sweep,
  nothing counts as an error, and there is no backoff. A claimed one can drop
  when the Mac sleeps or leaves the office. It is then released after 120 s
  without a reply, exactly like a powered-off fleet box, and the log gets info
  lines rather than warnings. The daemon claims it again when the bridge is back.
- **Ownership:** a box whose `PROXY_GET` owner (`ProxyHost`) is **any** of this
  host's own addresses counts as ours. That includes the tailnet `100.65.2.71`,
  which is the address an off-site box knows this host by. The list is read
  at startup from `ip -o -4 addr show`; loopback and link-local addresses
  are excluded, and `192.168.1.132` is always included. A user unit has no
  `network-online.target`, so the daemon can start before `tailscale0` has its
  address. For that reason, an owner that matches none of the addresses makes
  the daemon read them again, at most once a minute. A box owned by another
  host (whitebeast's stack) is still skipped.
- **`--status`** lists the extra hosts and shows which ones are claimed. It
  reads `/tmp/retro-chat/discovery.json`, which the running daemon publishes:

  ```
  extra hosts (outside 192.168.1.0/24; /home/voidsstr/.retro-fleet/extra-hosts.txt):
    192.168.4.138    not claimed - probed every sweep (offline is normal for it)
  ```

- **Prerequisites (outside the daemon):** the route must be approved in the
  retro tailnet, and this host must run with `--accept-routes`. With both in
  place, `ip route get 192.168.4.138` shows `dev tailscale0`, and
  `RetroConnection('192.168.4.138', 9898)` works whenever the bridge is up.
  The box's hand-off note is
  [`docs/machines/192.168.4.138-NSC-C575328353D.md`](../docs/machines/192.168.4.138-NSC-C575328353D.md).
  The note tracks whether the daemon has actually been seen claiming the box,
  and lists what to check when it does not.

Tests: `tests/python/test_chat_daemon_extra_hosts.py`. The `load_daemon()`
helper in `chat_fake_agent.py` points the list at a temporary file, so no test
ever reads the real list or reaches a real box.
The env names and the default path are pinned separately, on a daemon
imported the way the service imports it.
That module skips only against an nsc-assistant checkout whose git history
never contained the feature, and it says so in the default `-q` summary.
Once a commit that added the feature is in the history, a daemon without the
feature makes the tests FAIL rather than skip.

## Files

| File | Purpose |
|------|---------|
| `retro_chat_brain.py` | The processor service: inbox → Agent SDK loop → outbox. |
| `retro_brain_tools.py` | The fleet tools (`retro_list_machines`, `retro_command`, `retro_screenshot`, `retro_upload`, `retro_download`, `ai_*`, plus the OMEN fan tools when present): `build_retro_tools()` returns them, `build_retro_server()` serves the same objects as the in-process MCP server. |
| `retro_brain_backends.py` | The backend registry (Claude / Ollama / OpenAI-compatible, the fallback, reachability), shared with the web bridge. |
| `retro_brain_ollama.py` | The local-model backends: one tool loop with `SessionPool`'s interface, over Ollama `/api/chat` (NDJSON) or OpenAI `/v1/chat/completions` (SSE, bearer key). |
| `retro_knowledge_client.py` | The brain's side of shared memory: spool writer, the socket client with its read-only keyword fallback, the context formatter, and the helpers behind the `knowledge_*` tools and `/remember` `/recall` `/forget`. |
| `retro_brain_guard.py` | The brain's tool policy, as a `can_use_tool` callback and a PreToolUse hook: no cloud deployment, no changes to the SpecPicks or AislePrompt systems, and - for retro PC chats only - not the shared-memory store's files or the operator CLI (`protect_knowledge`). |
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
| `RETRO_BRAIN_PROMPT_TIMEOUT` | `7200` | wall-clock cap per prompt, seconds (2 h, user directive 2026-12-15); `0` = none |
| `RETRO_BRAIN_PERSISTENT` | `1` | `0` = spawn a fresh `claude` per prompt (old path) |
| `RETRO_BRAIN_IDLE_CLOSE` | `1800` | close a machine's idle `claude` process after this |
| `RETRO_BRAIN_SESSIONS` | `~/.retro-fleet/brain-sessions.json` | where the session ids are kept |
| `RETRO_CHAT_ROOT` | `/tmp/retro-chat` | must match the daemon |
| `ANTHROPIC_API_KEY` | (unset) | uses `claude` CLI login if absent |
| `RETRO_BRAIN_BACKENDS` | `~/.config/retro-chat-brain/backends.json` | the backends config (absent = Claude only) |
| `RETRO_BRAIN_BACKEND` | (unset) | overrides the config's `default` backend id |
| `RETRO_BRAIN_OLLAMA_STATE` | `~/.retro-fleet/brain-ollama` | local-model conversations (every local backend, both kinds), one `<key>.json` (0600) per chat |
| `RETRO_BRAIN_WEB_MAX_CONCURRENT` | `2` | web admin prompts running at once (`0` = no cap); retro PCs are never held by it |
| `RETRO_BRAIN_WEB_IDLE_CLOSE` | `600` | close a web chat's idle `claude` process after this many seconds |
| `RETRO_BRAIN_WEB_MAX_LIVE` | `4` | web chats that keep a live `claude` (280-650 MB each) at once; the least recently used idle one is closed first and resumes from its saved session (`0` = no cap) |
| `RETRO_BRAIN_WEB_STATE` | `~/.retro-fleet/brain-web` | one backend-neutral transcript (0600) per web chat, for a change of model |
| `RETRO_BRAIN_BOX_STATE` | `~/.retro-fleet/brain-handover` | a retro PC's local-model turns (0600, last 12), handed to Claude when it answers that box (the fallback); a box that only talks to Claude never writes one |
| `RETRO_BRAIN_KNOWLEDGE` | `1` | `0` = no shared-memory capture or injection (the tools then answer "switched off"); see README-knowledge.md |
| `RETRO_KNOWLEDGE_HOME` / `RETRO_KNOWLEDGE_SOCK` / `RETRO_KNOWLEDGE_STATUS` | `~/.retro-fleet/knowledge`, `$XDG_RUNTIME_DIR/retro-knowledge/{knowledge.sock,status.json}` | where the shared-memory store, socket and status live (the tests point all three at a tmp dir) |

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
   "admin": {"id": 3, "name": "...", "email": "..."}, "backend": "spark-deepseek"}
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
  `-timeout` and `-interrupted` (after the answer). A backend note - `-000000`,
  or the automatic fallback's note, which is the answer's first numbered chunk
  - also carries `"backend": "<id>"`, the backend that answers; the bridge
  labels the reply with it, so a reply Claude wrote for a chat set to DeepSeek
  shows as Claude's.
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
instructions", and consent does not carry across it - see "Backends").
The daemon leaves unclaimed keys' outbox files for an hour, then moves them to
`failed/`, so the bridge must consume promptly.

## Backends: Claude, or a local model (Ollama or OpenAI-compatible), with a fallback

`retro_brain_backends.py` reads `~/.config/retro-chat-brain/backends.json`
(`RETRO_BRAIN_BACKENDS` overrides the path). **No file = one backend, Claude,
the default = exactly the old behaviour.** The example
(`config/retro-chat-brain/backends.example.json`) is the live setup - DeepSeek
on SPARK as the default with the fallback to Claude, the user's decision of
2026-12-01 - in the three groups the site's Chat tab switches between, SPARK |
RTX 5090 | Claude (the RTX 5090's models listed live, see "Groups and the RTX
5090's models" below):

```json
{"default": "spark-deepseek",
 "fallback": "claude",
 "backends": [
   {"id": "spark-deepseek", "kind": "openai", "label": "DeepSeek V4.1 Flash on SPARK",
    "group": "spark", "groupLabel": "SPARK",
    "url": "http://SPARK.attlocal.net:9931", "model": "deepseek-v4.1-flash",
    "key_file": "~/.config/retro-chat-brain/spark-llm.key"},
   {"id": "rtx5090", "kind": "ollama", "label": "RTX 5090",
    "group": "rtx5090", "groupLabel": "RTX 5090",
    "url": "http://127.0.0.1:11434", "models": "auto", "max_models": 30},
   {"id": "claude", "kind": "claude", "label": "Claude",
    "group": "claude", "groupLabel": "Claude"}],
 "openai": {"timeout_s": 300, "max_tool_rounds": 12, "max_tokens": 4096,
            "context_tokens": 16384, "allow_confirm": false, "host_file_tools": false},
 "ollama": {"think": false, "keep_alive": "30m", "timeout_s": 300, "max_tool_rounds": 12,
            "num_ctx": 16384, "allow_confirm": false, "host_file_tools": false},
 "omen": {"control_from_boxes": false}}
```

- **Three kinds**: `claude` (the Agent SDK path, full toolset); `ollama`
  (Ollama's native `POST /api/chat`); `openai` (any server speaking the OpenAI
  chat-completions API - llama.cpp's llama-server, vLLM, SGLang, LM Studio:
  `POST {url}/v1/chat/completions`, `stream: true`, Server-Sent Events, an
  `Authorization: Bearer` key). SPARK no longer runs Ollama (its `/api/*` are
  404 there): it runs llama-server with DeepSeek, so it is an `openai` backend.
- **Selection per prompt**: a web chat's `backend` if it names a configured one,
  else the default (an unknown id answers with the default and says so at the
  top of the answer). An entry with `"models": "auto"` is asked for by
  `<entry id>:<model>`: that model when the server lists it, else "not
  configured" (the default, with the note); its placeholder (the entry's own
  id), or one of its models while its server is down, is answered by the
  FALLBACK when one is configured, with a note - see "Groups and the RTX
  5090's models" below. **A retro PC gets the default** - with the live
  setup, DeepSeek - **unless its retro_chat (0.17.0+) sent a pick**: see "A
  retro PC's pick" below.
  `RETRO_BRAIN_BACKEND` overrides `default`. Ids are lower case; a reference
  to one - a request, `@<group>`, `default`, `fallback`, `RETRO_BRAIN_BACKEND`
  - is matched case aside (`SPARK` is `spark`).
- **Validation**: ids `[a-z0-9:._/-]{1,80}`; kinds `claude` / `ollama` /
  `openai`; a local backend's `url` is a server root (`http(s)://host:port`, no
  path, no credentials) and `model` is required - **except on an `ollama`
  entry with `"models": "auto"`, where `model` must be ABSENT** (giving both
  breaks the file); `models` may only be `"auto"`, only on an `ollama` entry;
  `group` matches `[a-z0-9_-]{1,40}`; `key_file` is absolute or starts with
  `~/`. Unknown keys are ignored; a wrong VALUE (bad id, duplicate, a
  `default` that names nothing or an auto entry, a setting of the wrong type,
  a `fallback` that is not a string, bad JSON) makes the whole file broken:
  the brain logs `BACKENDS CONFIG BROKEN` at ERROR and uses Claude only - for
  EVERY prompt, retro PCs included, within ~2 s of the edit (the file is
  re-read). Never a crash, never a silent re-route.
- **Edits apply without a restart**: the brain re-reads the file when it changes.
- **The Ollama settings** (`"ollama"`, global, and each may be overridden on
  one backend): `think` (off: snappier fleet turns; a model that rejects the
  field is asked again without it), `keep_alive`, `timeout_s` (the longest
  silence on one request - a cold model load takes a minute), `max_tool_rounds`
  (then one request without tools makes the model answer), `num_ctx` (the
  context asked for; changing it reloads the model on the server; `null` =
  server default), `allow_confirm` and `host_file_tools` (below).
- **The openai settings** (`"openai"`, global, each overridable per backend):
  `timeout_s` (the longest silence: the server says nothing while it reads the
  prompt - see the speed note), `max_tool_rounds`, `max_tokens` (the most one
  request may generate, **reasoning included**; `0`/`null` = the server's
  default; a reply that spends it all reasoning is an error that says to raise
  it), `context_tokens` (the prompt budget: system prompt + tools + history +
  this prompt are fitted into it before each request; the server may allow far
  more - SPARK 128k - but every token sent is read before the answer starts),
  `allow_confirm` and `host_file_tools` (below, the same as Ollama's).
- **`key_file`** (openai): a `chmod 600` file holding the server's bearer key
  (SPARK's is `~/.config/retro-chat-brain/spark-llm.key`). It is read for every
  request - never at config load, never cached, never logged - so a rotated key
  or a fixed chmod takes effect at once. A key file that is missing, empty,
  not one line, or readable/writable by group or others (like ssh with a
  private key) makes that ONE backend unavailable with the reason (and, with a
  fallback, Claude answers) - never a broken config, never a crash. Any copy of
  the key in a server's error text is scrubbed (`[key]`) before it can reach a
  log, a chat or an exception.
- **The bridge's model picker**: `describe_for_site()` →
  `[{id, label, kind, reachable, detail}]` (+ `group`/`groupLabel` when the
  config names them, and an auto entry's rows - below). An Ollama backend is
  reachable when `GET /api/tags` answers within 3 s AND lists its model; an
  openai backend when its key file is usable, `GET /health` answers (no key;
  503 = still loading; 404 = no such endpoint, `/v1/models` decides) and
  `GET /v1/models` accepts the key AND lists its model (`data[].id`/aliases).
  Cached 60 s, servers probed in parallel; Claude is always reported
  reachable. Also `load_backends() -> (backends, default_id)` (the fixed
  backends), `backend_for(id)`, `cfg.resolve(id)`, `cfg.names_auto(id)` (the
  bridge's reply label), `auto_models(entry)`, `backend_available(backend)`,
  `mark_unavailable(backend, why, silent=, server=)`, `Registry().current()`.

**Groups and the RTX 5090's models** (2026-12-01, the user: "allow the user to
switch between using the spark, using the 5090 with a specific model or using
claude"). The site's Chat tab (lanparty `8f9b5da`) shows one segment per
GROUP of the rows the bridge sends, in first-appearance order, a model select
for a group with several rows, and a status dot from each row's `available`:

- **`group` / `groupLabel`** on any entry: the site's segment and its name.
  `group` must match `[a-z0-9_-]{1,40}` - the site's own rule - or the file is
  broken (Claude only, `BACKENDS CONFIG BROKEN`); `""`/absent = the default,
  the entry's id. `groupLabel` is one line, cut at 40; default: the entry's
  label. A config without either behaves exactly as before.
- **`"models": "auto"`** on an `ollama` entry, instead of `"model"`: its rows
  are the server's models, read LIVE - `GET /api/tags`, then `POST /api/show
  {"model": name}` for each model not seen before (cached per name AND digest,
  so a re-pulled build is asked again). Only a model whose `capabilities`
  include **`tools`** and not **`embedding`** is offered: the brain needs tool
  calls. An Ollama older than 0.6 reports no capabilities: every model is kept
  and that is logged once; a model whose `/api/show` fails is left out until it
  answers (asked again after 60 s). Optional **`include`** / **`exclude`**:
  lists of fnmatch patterns on the model name - a model must match one include
  and no exclude, and include also ORDERS the rows (by the first pattern a model
  matches, then by name, `qwen3:8b` before `qwen3:14b`); without include the
  rows are in that name order. **`max_models`** caps the rows (default 30, at
  most 40 - the site takes 40 rows in all). The list is cached like the
  reachability check (60 s); one bridge pass reads `/api/tags` once per server.
- **A row** is `{id: "<entry id>:<model>", label: <model>, model: <model>, kind:
  "ollama", group, groupLabel}` - e.g. `rtx5090:qwen3:14b`,
  `rtx5090:openbmb/minicpm-v4.5:latest`. **The id lower-cases the model's name**
  (the site, the bridge and the daemon take lower-case ids only), while the
  label, `model` and every request to the server keep the name exactly as
  `/api/tags` lists it: `qwen3:4b-instruct-2507-q4_K_M` is the row
  `rtx5090:qwen3:4b-instruct-2507-q4_k_m`, and a request for it in any case (the
  name as listed too) is mapped back to that name. Until 2026-12-15 such a name
  was skipped (the bridge logged `... is not a valid backend id` for it and for
  `openbmb/minicpm5-2b:q4_K_M` at every start). Two names that differ only in
  case would share one id: ONE is offered - the name already in lower case, else
  the first listed, among the names known to use tools - and the clash is logged
  once. So while the lower-case name's `/api/show` is still out (or failed) the
  other one answers for the id, and the id moves to the lower-case one once its
  capabilities are known; every such move is logged (`the id 'rtx5090:qwen3:8b'
  now answers with the model 'qwen3:8b' ... (until now 'Qwen3:8b')`). A name
  that cannot form a valid id even lower-cased (too long, `@`, `+`) is **skipped
  with one log line, never mangled** into a different id. `include`/`exclude`
  match the name case aside, like the id it forms: `"exclude": ["qwen3:8b"]`
  also leaves out `Qwen3:8b`, which would otherwise be offered as
  `rtx5090:qwen3:8b`. The entry's own id must leave room (at most 60 characters)
  and, without a `group`, be a valid group itself; no other entry's id may start
  with `<entry id>:`.
- **The placeholder**: a server that does not answer, or offers no tool-capable
  model, is ONE row `{id: "<entry id>", label: <groupLabel>, kind: "ollama",
  group, groupLabel}` with `reachable: false` and the reason in `detail`
  (`unreachable: connection refused`, `none of the models on 127.0.0.1 can use
  tools ...`). The site shows the group offline ("Ollama is not running on the
  host") and still lets it be picked: the brain then answers with the fallback.
- **Routing a request by id** (`cfg.resolve()`, `BackendRouter.pick_async()`): a
  web chat's `rtx5090:<model>` is that model - an ordinary `ollama` backend on
  the entry's `url` with the entry's settings - ONLY when `<model>` is on the
  entry's current list; a miss reads the list again once (at most every 5 s
  per server), so a model pulled a minute ago works. Anything else - not on the
  list, not tool-capable, excluded, or no such shape - is **"not configured"**:
  the default answers, with the usual note. **A requested id can never select a
  model name, URL or path the server did not list.** The list is read in a
  thread (`pick_async`), never on the event loop; `pick()` alone uses only what
  is cached.
- **While the server is down**, a model on its LAST list still resolves, and
  the fallback rules apply (`[qwen3:14b is not answering right now
  (unreachable: connection refused) - answering with Claude.]`). The entry's
  own id (its placeholder), or a model it never listed, never reaches the
  server at all: the fallback - with no fallback, the default - answers, with
  `[RTX 5090 is not answering right now (<why>) - answering with Claude.]`
  (the GROUP's label: `groupLabel`, else the entry's label).
  Never a crash, never a silent swap: every note's chunk carries `"backend"`,
  so the site labels the reply with who answered, and a 5090 reply carries its
  full `rtx5090:<model>` id.
- **The reply's label** (2026-12-01 review): the bridge labels a reply with the
  id the chat asked for, and the brain's note relabels it whenever ANOTHER
  backend answers - it says nothing when the requested one does. So the
  bridge never guesses the default for an id naming an auto entry (one of its
  models, or its placeholder) whose shape could be a row, even when its own
  view does not hold it: the bridge is another process with its own 60 s
  cache, which can still show the RTX 5090 offline a minute after the
  operator started Ollama while the brain sees it up and answers with
  `rtx5090:qwen3:14b` (that reply used to be labelled SPARK). A malformed id
  (`rtx5090:`, `rtx5090:-x`) gets the default, as the brain answers it.
- **One model's failure is that model's** (2026-12-01 review): an auto entry's
  models share ONE server, so what failed decides what is held. The server
  answered and THIS model's request failed - HTTP 404/500 (`/api/show` reads a
  model's metadata without loading it, so a model the installed Ollama cannot
  load can still report `tools`), an error in the stream, or a silence - holds that model
  alone, with its own reason in the note; the entry's other models stay
  available, its silence record and canary are its own, and another model's
  answer does not clear it. A server that cannot be reached at all (refused,
  timed out, dropped, a name that does not resolve) holds every model on it.
  A fixed backend is one model on its server and is held as a whole, as before.
- **An auto entry cannot be the default** (nor `RETRO_BRAIN_BACKEND`, which then
  warns) - the default is one fixed backend, and a retro PC with no pick gets it. Nor
  the fallback (a local model; a warning, no fallback). Its models get the
  same local-model safety cut as any ollama backend: fleet tools only, no
  shell, no host files, no `confirm=true` (unless the entry sets
  `allow_confirm`/`host_file_tools`, exactly like any other ollama entry).
- **The bridge sends** (`site_backends()`) at most 40 rows, grouped, each
  `{id, label, kind}` plus `group` (the row's, else its id when that fits the
  site's rule - otherwise none, which the site reads the same way), `groupLabel`
  (else the label, cut at 40), `model` (the auto rows; display only) and
  `available` (a real boolean, from `reachable`; left out when unknown). The
  old ` (unreachable)` label suffix is gone (the site strips it from an older
  bridge). Every field is made safe for the site's strict validator - which
  refuses the WHOLE poll for one bad row and would take the Chat tab's list
  down: control characters, lone surrogates and over-long text are cleaned up,
  an unsendable id or kind drops only its row, and past 40 rows the biggest
  group loses its last rows first (never the default, never a group's last
  row). The status file lists `offlineBackends` too.

**The automatic fallback** (`"fallback": "claude"`; absent = no fallback =
the old behaviour). A prompt routed to a LOCAL backend (kind `ollama` or
`openai`) that is **not available** is answered by the fallback instead, with
a note at the start of the reply, built from the labels:

    [DeepSeek V4.1 Flash on SPARK is not answering right now (connection refused at
    SPARK.attlocal.net:9931) - answering with Claude.]

- **Not available** = the cached reachability check fails (unreachable,
  refused key, model not served, still loading), the key file is missing or
  too open, or the request itself fails - connection refused, DNS failure,
  timeout or a dropped stream, HTTP 401/403/404/5xx, or 429/503 after its one
  retry - **before** the model streamed any answer text and before it ran any
  tool. Reasoning alone does not count as an answer, nor does whitespace.
- **Once answer text went out or a tool ran, there is no fallback**: the
  prompt is never re-run on Claude (no double actions, no double answers); the
  error is reported exactly as before.
- **A down server costs nothing per prompt**: the check is the 60 s cache
  (`backend_available`; an uncached check runs in a thread, at most a few
  seconds - a closed port measured 1.5 s), and a request that fails marks the
  backend down for that window (`mark_unavailable`) - for one of an auto
  entry's models, that MODEL unless the server itself could not be reached
  (see "One model's failure is that model's" above).
- **A server that goes SILENT costs its `timeout_s` once** (2026-12-01
  review). llama-server answers `/health` and `/v1/models` from its HTTP
  thread even when it cannot serve a request: with every slot taken it
  **queues** the request - no 429/503, it says nothing at all - and a hung
  inference loop looks the same. So a request that got nothing back for its
  whole `timeout_s` holds the backend down for **5 minutes**, doubling on each
  silence in a row up to **30**; after the hold, before it gets a prompt, it
  must answer a **1-token test request** (openai `max_tokens: 1`, not
  streamed; Ollama `num_predict: 1` with the backend's own `num_ctx`, so the
  model is not reloaded) within **15 s**. One that does not is held again,
  twice as long; the first real answer clears the record. A server stuck for
  an hour costs one prompt its 300 s and later prompts at most 15 s each, once
  per hold; the rest go straight to Claude. For one of an auto entry's models
  (the RTX 5090's) the hold, the canary and the record are that model's own:
  the server's other models are not held, and only that model's own answer
  clears it.
- It applies to retro PCs and web chats alike, whether the local backend was
  the default or picked. **One hop only**: the fallback must name a configured
  Claude backend; one that names nothing, or a local model, is logged as a
  WARNING at load and means no fallback. Every fallback is logged at WARNING
  with its reason (`host=... seq=...: spark-deepseek is not available (...) -
  answering with claude`).
- **Memory across a fallback**: a web chat's `WebMemory` records the turn as
  Claude's, so the local model gets it handed over next time (and the turns it
  was handed before it failed are not handed over twice). For a retro PC the
  fallback's prompt and answer are appended to the local model's history, so
  when DeepSeek is back it knows what was said; and Claude, which answers from
  its own resumed session for that box, gets the turns the local model
  answered since Claude last answered there - the same recap a web chat gets,
  in front of the prompt (`Brain.box_memory`: the last 12 turns, each clipped,
  in `~/.retro-fleet/brain-handover/<ip>.json`, 0600, `RETRO_BRAIN_BOX_STATE`;
  a box that only ever talks to Claude never writes one).
- **Consent does not carry across a recap** (2026-12-01 review). Claude's
  session for a box can END on its own "shall I reboot .124? reply yes"; the
  user declined that to DeepSeek; a later fallback "yes" then reached Claude
  alone - its own question, answered. The recap now shows the decline and says
  that a yes to a question asked in or before those turns - by Claude or by
  the other model - is not confirmation of a gated action (`confirm=true`):
  Claude asks again. With no local turn in between, Claude's own question IS
  the last turn and a yes answers it, as always, so the confirm flow still
  works through an outage.

**What a local default means for a retro-PC user.** With DeepSeek as the
default, a retro PC chats with a model that has the **fleet tools only** - no
shell, no host files, no web, no skills, no CLAUDE.md - and **cannot confirm
a gated action** (REBOOT, DELETE, 3dfx drivers, an EXEC that reboots ...): it
tells the user that needs Claude (or the operator). A web admin can pick
Claude for such work; a retro PC gets Claude only through the fallback.

**Speed (SPARK, measured 2026-12-01).** About 25 tokens/s generating and
100-260 tokens/s reading the prompt: an 18k-token prompt waits ~70 s for its
first token, which is why `timeout_s` is 300 and the prompt is the compact
one (~1k tokens). llama-server keeps the last prompt in its cache and reads
again only what follows the first message that changed, so the openai kind
keeps the start of the prompt still: tool-call ids are numbered (`call_N`),
each tool round repeats the previous request and adds to it (the live smoke
test's second round read 45 new tokens with 768 cached), and cuts are made in
steps (2026-12-01 review) - the history drops to half its 40-message bound in
one go instead of one turn per prompt, and once a prompt is over its budget
every older tool output of that prompt is shrunk at once and stays shrunk, so
a round changes only the output the round before showed in full. (Cutting a
little on every request had SPARK re-reading ~7k tokens on every prompt once a
chat's history was full, and ~14k on every round of a long tool loop.) What
is still read again: on each new prompt, the previous turn from its first
long tool output on (history keeps tool output at 1500 characters, the live
prompt showed up to 6000); the whole history once per halving; the forced
final round after `max_tool_rounds` (it offers no tools, and the tool list is
part of the prompt's start); and everything on the first prompt after
llama-server dropped the chat from its cache - which is why `context_tokens`
stays 16384 although SPARK takes 128k. "Is the fleet up?" took 11.6 s with one tool
round (first answer token at 9.8 s). Reasoning is on and arrives as
`reasoning_content`: it is counted (logged as a size) and the status line says
the model is thinking - it is never part of the answer.

**The local-model loop** (`retro_brain_ollama.py`) is the same for both local
kinds: send the conversation and the tools; every tool call runs through the
**same handler** the Claude path uses (so the confirm gate applies), its
result goes back, repeat until the model answers. Ollama speaks NDJSON; an
openai server speaks SSE (`data: [DONE]`, `:` keep-alive comments, CRLF,
events split across reads, an `error` event mid-stream - all handled), its
tool calls assembled from fragments by index (arguments cut mid-JSON), a 429/503
retried once after a short wait (Retry-After honoured up to 10 s). It plugs
into `run_prompt()` without changing it for Claude: `OllamaPool` has
`SessionPool`'s `get()/discard()`, the session's `ask()` yields SDK-shaped
`StreamEvent` / `AssistantMessage(ToolUseBlock)` / `ResultMessage`, and
`NullSessions` / `SingleAccount` stand in for the session store and the
account manager. HTTP is a small stdlib asyncio client, so nothing new is
installed in `.brain-venv`, and a cancelled prompt (the 15-minute cap) closes
the socket at once (the server stops generating). There is no cancel signal
from the site to the brain: a reply the site no longer wants stops being
forwarded by the bridge, and the brain finishes it (or the cap stops it).

What a local model does **not** get, on purpose (both kinds, exactly the same):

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
- tool arguments are validated against the tool's schema (a malformed or
  incomplete call is told to the model and never run), and tool output is
  clipped (6000 characters live, 1500 kept in history);
- not CLAUDE.md (about 65k tokens - more than qwen3:14b's whole context, and
  about 4 minutes of prompt reading for SPARK's DeepSeek): a compact prompt
  with the fleet rules that matter (about 1k tokens) instead;
- not images: a screenshot becomes a note that the model cannot see it.

Conversation memory for local models is per chat key and shared by every local
backend (both kinds): the last 40 messages, in memory and in
`~/.retro-fleet/brain-ollama/<key>.json` (0600, Ollama's message shape; an
openai request gets it converted, with tool-call ids), fitted to the context
budget before each request (older tool output of the same prompt shrinks
first, then the oldest history goes, a whole turn at a time - the openai kind
makes both cuts in steps, see the speed note). A web chat that
switches between two local backends keeps that memory; a web chat that
switches between Claude and a local model keeps its conversation through
`WebMemory` (see "Web admin chats"). The failure message names the local
model and its server, never the Claude accounts.

**Do not start or enable the dev host's own `ollama` service for this** - the
operator stopped it for the RTX 5090 Xid 79 investigation
(`docs/host-issues-log.md`). LISTING the `rtx5090` entry's models only reads
`/api/tags` and `/api/show` (no model is loaded); while the service is off the
site shows the RTX 5090 offline and the brain falls back to Claude for it.
**Once the operator runs it, a web chat set to one of its models RUNS ON THE
5090**: `POST /api/chat` loads that model onto the GPU and Ollama keeps it
resident for the `ollama` block's `keep_alive` (`30m` in the example), with up
to `OLLAMA_MAX_LOADED_MODELS` of them at once; the silence canary is a 1-token
`/api/chat` too. Count the brain as a source of GPU load in any crash triage.
Whether the service runs is the operator's call.
Point other backends at the LAN hosts that serve models - SPARK (llama-server,
kind `openai`, port 9931; 192.168.1.217 on 2026-12-01) and whitebeast (Ollama:
a fixed `"model"` entry, or `"models": "auto"`) - by host name: DHCP moves the
addresses.

## A retro PC's pick (retro_chat 0.17.0, 2026-12-02)

The user (2026-12-02): "update the retro chat console program to support the
spark, the 5090 or claude as options to select upon startup. follow the same
path as the retro lan website". So a retro PC's choice travels exactly like a
site chat's - as the inbox file's `"backend"`:

1. **retro_chat.exe** asks at start-up - `1) SPARK  2) RTX 5090  3) Claude`,
   Enter = SPARK - and again on `:model`; `:model <id>` picks one backend by id
   (`:model rtx5090:qwen3:14b`), in any case: since **retro_chat 0.18.1** the
   client lower-cases the id's ASCII letters before it checks and sends it, so
   `:model rtx5090:qwen3:4b-instruct-2507-q4_K_M` (the name as `ollama list`
   shows it) sends `rtx5090:qwen3:4b-instruct-2507-q4_k_m` - the daemon's tag
   takes lower case only. 0.18.0 and older refuse an id with a capital letter
   (type it in lower case there). Every prompt then goes out as
   `PROMPT_PUSH [[backend:@spark]] <prompt>` (`@rtx5090`, `@claude`, or the id).
2. **The daemon** (`split_backend_tag`) cuts a leading
   `[[backend:(@?[a-z0-9:._/-]{1,80})]] ` off the prompt - inbox and history
   both - and writes it as `"backend"`. A prompt without it (any older client)
   is saved exactly as before, with no `"backend"` key.
3. **The brain** reads `"backend"` for a retro key as `meta` (`source:
   "retro"`) and routes it with the same `pick()` as a web chat.
   **`"@<group>"`** is the group's first entry in config order
   (`BackendConfig.for_group`): a fixed entry is its id; an auto entry is its
   FIRST LISTED model - the `include` order - or, with none listed, its
   placeholder (the fallback answers, with a note). An unknown group is "not
   configured": the default, with the note.

What "RTX 5090" means is therefore config: the live entry has
`"include": ["qwen3.8:27b", "qwen3:14b", "*"]` and `"num_ctx": null`, so the
5090 pick is **qwen3.8:27b at the server's own context (65536)** - the model
and context the SpecPicks agents load (`FLEET_LOCAL_MODEL`), so a chat does not
make Ollama swap models (one swap = 1-2 min of `llama-server` start-up here).
Ollama runs ONE request at a time (`OLLAMA_NUM_PARALLEL=1`): while those
agents are sending work, a 5090 chat waits its turn (measured 2026-12-02:
115-170 s in the queue for ~2 s of model work).

A box's conversation keeps one memory across picks, as before (the local
history, and a Claude recap of turns it missed). Tests:
`test_chat_daemon_backend_tag.py` (daemon), `test_retro_chat_backend_pick.py`
(the client's true source compiled natively; what it sends is run through the
real daemon parser), and the retro-PC cases in `test_brain_model_groups.py`.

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
registry, the openai kind's config, key files, probes and the fallback's
validation), `test_brain_ollama.py` (the tool loop against a fake Ollama server,
`fake_ollama.py`), `test_brain_openai.py` (the openai kind against a fake
llama-server, `fake_openai.py`, shaped by a real SPARK stream),
`test_chat_brain_fallback.py` (a local default and the automatic fallback to
Claude end to end through the brain - both local kinds, a server that goes
silent, the hand-over to Claude for a retro PC and the consent rule, a key
quoted back across a cut), `test_brain_model_groups.py` (groups,
`"models": "auto"` - the tool filter, include/exclude/cap, upper case in a
name (a lower-case id, a request in any case, a case-only clash), names that
cannot be ids, the caches, the placeholder - and routing `rtx5090:<model>`
through the brain), `test_brain_web_bridge.py` (also: every poll checked
against a port of the site's strict validator, `site_contract.py`; hostile
rows; the 40-row cap; a 5090 reply labelled with its full id, upper case in the
model's name included), `test_brain_tools_omen.py`. They run
under the suite's python; under `.brain-venv` two more tests build the real SDK
message classes.


## The idea builder (LAN party ideas, local AI only)

`scripts/retro_idea_builder.py` (unit `retro-brain-idea-builder`) builds the
ideas a host has **approved** on the LAN party site's Ideas board, oldest first,
on this host with a local model only. It checks each one is safe, commits the
result to the `retro-ideas` repo and deploys it. The details are in the
docstrings of `retro_idea_builder.py` and `retro_idea_ship.py`. In short:

- **Approval:** nothing is built until a host (an admin, `ADMIN_EMAILS`) edits
  the idea if it needs it and clicks **Build it**. Every idea starts in `review`.
- **Model:** the first of `hosts` (default `["spark", "i7-5090"]`) that answers:
  the Spark's `qwen3.8-flash-next`, or while the Spark is down the RTX 5090 PC's
  `mistral-5-nano`. Calls go through the local AI chain with that explicit list,
  so they never fall back to a hosted model, and the chain's per-host off switch
  applies. Every prompt is cut to fit the 5090 PC's 16,384-token slot.
- **Plan first:** the model's first action must be a plan. The plan lists the
  goal, where it runs (host, retro PCs, web, docs), the platforms, every file
  and its purpose, a build command, a test command, the deploy and the risks.
  The plan is validated (README.md is required, and code needs a test) and
  safety-reviewed. Nothing is written or run until the plan is approved, and
  a refused plan holds the build. The model may revise the plan up to three
  times; each revision is reviewed again. Finish is refused while a planned
  file is missing or while the plan's build or test command fails in the
  sandbox. The approved plan is kept as `PLAN.md`.
- **What it may build:** any software or content for the host or the retro
  PCs, as long as it causes no significant harm. `HARM_POLICY` in
  `retro_idea_ship.py` is the one statement of that, and the system prompt and
  all three checks quote it. The toolchains are python3, gcc, make, node and
  `i686-w64-mingw32-gcc` for Win32/XP programs. **Binaries come only from
  source:** before the review, the builder deletes every binary and re-runs
  the plan's build command, so only those rebuilt binaries ship, and any other
  binary blocks.
- **Safety (fail-closed, `retro_idea_ship.py`):**
  - **Before:** the idea is screened, first by a pattern list, then by the
    local model. Malware, spying, stealing, attacking machines and the like are
    **held** and never built. Then the plan is reviewed the same way.
  - **After:** every file is pattern-scanned. Remote code download, encoded
    execution, reverse shells, secrets, keylogging, autostart, destructive
    commands, firewall/boot changes, miners and large encoded blobs all block.
    In `.md`/`.txt` only the worst of those block, because a person reads those
    and nothing runs them. The local model then reads every file as a
    reviewer, which separately clears the web page and the client files.
  - A block from either check **holds** the build: no commit, no deploy, and
    the reason shows on the card.
- **Commit:** every cleared build goes to `ideas/<label>/` in
  `voidsstr/retro-ideas` (private), pushed, from the builder's own clone under
  `~/retro-idea-workshop/_repos/`. If the model names a better home, the same
  files also go on a branch `idea/<label>` of that repo, pushed only to its
  local checkout and never to its default branch or GitHub. Today the only other
  home is `retro-agent`: `scripts/game-servers/ideas`, `scripts/dosgames/ideas`
  or `docs/ideas`.
- **Deploy:** the builder acts on `DEPLOY.json`, never the model, and only on
  what the review cleared:
  - **Web page:** a static folder, copied to `~/retro-ideas-serve/<label>/` and
    served by `retro-ideas-http` at `http://192.168.1.132:8182/<label>/`. It is
    static only, carries a CSP and serves no links or dot-paths.
  - **Host files:** a folder copied to `~/retro-ideas-host/<label>/` for a
    person to run. Nothing is started, enabled or installed.
  - **Files for the retro PCs:** text files and programs built from source,
    with no parentheses in names. Each
    is staged on the share at `Files\Retro-Ideas\<label>\` (written and
    verified one at a time by `sharewrite.py`), then uploaded to every box
    online now at `C:\RETRO_IDEAS\<label>\`. **Nothing is ever run on a box.**
  - **Game mods** (`"game"` in `DEPLOY.json`, code in
    `scripts/retro_idea_games.py`). A mod holds assets and configs for a game
    the fleet plays; today that is `quake2`. It spans the host and the boxes:
    - The plan names the game (`"games": ["quake2"]`). Its installed data is
      then mounted read-only in the sandbox at `/ref/quake2/baseq2` and
      `/ref/quake2/3zb2`, with format notes at `/ref/docs/quake2.md`
      (`scripts/idea_refs/`).
    - **Host:** the mod folder goes to `~/q2-server/idea<N>/`, and its own
      dedicated server runs as `retro-idea-quake2-<N>.service` (user unit) on
      a port from 27911-27919. Ports are recorded in
      `~/.retro-fleet/idea-game-servers.json`.
    - The builder writes `idea-server.cfg` itself. It sets `public 0` and no
      rcon, then includes the mod's cfg with the rcon, master, public, port,
      ip, map, exec and quit lines removed, then the first map.
    - The fleet's main Quake 2 server is never touched.
    - The deploy checks that the server answers a Quake 2 status query.
    - **Clients:** the mod and a join launcher (`Join ... - LAN.bat`) are
      staged in the existing `Games-Library\Quake2Complete\` title. Each
      write is verified, and it is not a new title, so GAMESYNC brings it to
      boxes that are off.
    - The same files are uploaded into `<GamesDir>\Quake2Complete\` on every
      box online now that has the title. Nothing is run.
    - Before anything is staged, the fleet's own library check
      (`scripts/validate-staged-library.py` `check_title`) runs on the title
      as it would be with the new files. If it gains a failure, nothing is
      copied. Build 1899's launcher (`%%RANDOM%%`) is why: it made the
      library NOT DEPLOYABLE.
    - The builder also refuses text files with control bytes, `%%VAR%%` in
      a .bat, and malformed 3ZB bot lines.
    - It also checks models and skins the way the game loads them:
      - a replacement MD2 needs the original's frame count (from pak0),
        glcmds, and offsets inside the file;
      - character skins must differ from each other, and none may be one
        flat colour.
    - An update that renames its launcher removes the lineage's old one from
      the library and the boxes. Only the builder's own file goes, recorded
      in `~/.retro-fleet/idea-game-servers.json`.
    - The deploy report counts the bots' kills in the server log: 3ZB bots
      are not real clients, so a status query never lists them.
    - **Refused outright:**
      - game code (`.so`, `.dll`, `.exe`: a server would load it natively);
      - a binary asset the plan's build did not make;
      - any file byte-identical to a file of the game, loose or inside a PAK.
    - Remove a mod server with
      `systemctl --user disable --now retro-idea-quake2-<N>`.
  - Other servers and services are never deployed automatically: `host_steps`
    says what a host must do.
- **Updates of earlier ideas:** an idea can say it updates an earlier idea
  that was built. On the Ideas page this is the "Updates an earlier build"
  picker; in the table it is `ideas.updates_idea_id`. Any kind of build can
  be updated: a mod, a page, a tool.
  - The claim carries `updates: {id, title, rootId, label}`, where `label` is
    the build folder of the lineage's first idea.
  - The builder starts the workspace from `ideas/<label>/` in retro-ideas and
    tells the model it is an update.
  - It commits over that same folder and deploys to the same places: the same
    served path, host folder, mod folder, server port and unit, and client
    folders.
  - An update waits in the queue until the idea it updates has a finished
    build. The site refuses an update of itself, or a loop.
- **Tracking:** the site's `ideas` table. `build_state` goes review → pending →
  working → done | failed | held. It also records `build_status`,
  `build_summary`, `build_commit`, `build_deploy`, `build_review`,
  `build_model` and `build_attempts`. It also records `build_percent`, the
  builder's live progress: 3 at screening, 15 at an approved plan, then up to
  70 as the planned files are written, 75 rebuild, 80 review, 88 commit,
  93 deploy, 100 done. It never goes backwards. Last, `build_howto`: how to use
  the result on a retro PC or the host. The builder writes that from what was
  actually deployed (the launcher to run, the server address, the folders, the
  URL), then adds the model's `how_to_use` notes.

  While a build works, each status line says what it is doing, for example
  "Writing mod/make_skins.py (step 7 of at most 60)". The Ideas page shows the
  line with a progress bar and refreshes every 5 s; a finished build shows
  "How to use it" open on the card. The Ideas page shows all of it to
  everyone, and a host can queue an idea again (Build again). A build that
  stops reporting for 30 minutes is re-queued, and fails after three tries.
  Declined and sandbox ideas are never built.
- **Working with a small model:**
  - A long file is read a page at a time (`read_file` with `from_line`).
  - A big file is written in parts (`write_file` with `"append": true`).
  - An answer cut off mid-file gets that advice back.
  - A build ends after six bad answers in a row, not six in total.
- **Isolation:** `~/retro-idea-workshop/idea-<id>-<slug>/`, a git repo of its own.
  The model can only list, read and write files there, and run commands in a
  bubblewrap sandbox: no network, no /home, only that folder writable, 120 s.
- **Config:** `~/.config/retro-chat-brain/idea-builder.json` (optional):
  `{"hosts": [...], "max_steps": 60, "poll_s": 60, "deploy": {"serve": true, "clients": true, "host": true, "game_server": true},
  "serve_root": "...", "serve_url": "...", "repos": {...}}`. Setting `"deploy": {"clients": false}`
  stops it copying to the boxes.

### Setting up the idea builder on a host

Both units run from the **main checkout** (`~/development/retro-agent`), never a
worktree, so pull `master` there first. Then:

1. **Prerequisites**, each of which `--check` or the first build fails on:
   - `bubblewrap`: `sudo apt install bubblewrap`. Without it the model's `run`
     actions are refused.
   - The local AI chain from `~/development/reusable-agents`, with the `spark`
     and/or `i7-5090` endpoints configured (`docs/local-ai-chain.md` there).
     The builder never calls a GPU host directly.
   - `LANPARTY_BRAIN_BRIDGE_TOKEN` in `~/.reusable-agents/secrets.env`. This is
     the same token the web bridge uses, and the site's `BRAIN_BRIDGE_TOKEN`
     secret must match it.
   - Push access to `git@github.com:voidsstr/retro-ideas.git` over SSH as the
     host user (`ssh -T git@github.com` must name `voidsstr`). The builder keeps
     its own clone under `~/retro-idea-workshop/_repos/`.
   - The share credentials `scripts/fleet/sharewrite.py` uses, for staging
     client files in `Files\Retro-Ideas\`.
   - `loginctl enable-linger $USER`, or neither unit starts after a reboot
     until somebody logs in.
2. **Install, enable and start both units:**
   `bash scripts/install-idea-builder.sh --start`. This runs `--check` first,
   installs `retro-brain-idea-builder` and `retro-ideas-http` into
   `~/.config/systemd/user/`, enables both (`WantedBy=default.target`) and
   creates `~/retro-ideas-serve/`.
3. **Verify:** `python3 scripts/fleet/host-duties.py` lists both as duties. It
   also probes their output: the builder's
   `$XDG_RUNTIME_DIR/retro-idea-builder/status.json`, and the web server's
   index on `http://127.0.0.1:8182/`. A builder the site refuses reads DOWN.
   "No local AI host answers" reads OK, because that is waiting, not a fault.
4. **Admins:** the site's `ADMIN_EMAILS` secret decides who may click
   **Build it**. An idea nobody approves is never built.

Remove with `bash scripts/install-idea-builder.sh --uninstall`. That keeps the
workshop and `~/retro-ideas-serve/`.
