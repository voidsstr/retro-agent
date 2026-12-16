# Retro Chat - in depth

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what the code has since changed, with a link to where.*

The brain itself - backends, reliability guarantees, setup and tuning - is
documented in [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md),
and the shared memory behind every chat in
[`scripts/README-knowledge.md`](../scripts/README-knowledge.md).

> ### 🖥️ New: the Retro Chat **brain** — a full Claude agent, on a 25‑year‑old OS
>
> A standalone Claude agent (built on the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) — the same engine behind Claude Code) runs as an **auto‑starting service** on your modern box. Type a prompt on the retro PC's console and it answers with the **full Claude toolset** (read/edit files, run commands, search the web) and can **operate the rest of the fleet** — no Claude Code window open anywhere.

![A Windows XP machine asks the on-prem Claude agent to re-theme its desktop, live](images/retro-chat-brain-hero.png)

*Real usage on a Windows XP box (`192.168.1.133`): the user types **"change my desktop background themed for geforce 4"** and the agent goes to work — reading files and running tools on the machine — with live status (`[subagent: running: Read]`) and a spinner streaming back to the 16‑color console.*

![The Retro Chat client running on the Windows XP desktop](images/retro-chat-brain-desktop.png)

*`retro_chat.exe` running natively on the XP desktop, driving a real task on the very machine it runs on.*

## Retro Chat — AI on a 25-year-old OS

| Welcome screen | Claude is working | Response rendered |
|---|---|---|
| ![welcome](images/retro-chat-welcome.png) | ![working](images/retro-chat-working.png) | ![completed](images/retro-chat-completed.png) |
| *Launch `retro_chat.exe` on any retro PC.* | *Green = what the AI is doing right now. Yellow = waiting for first token.* | *Response streams in real-time, word-wrapped for the console.* |

### How the chat pipe works

```
   Retro PC (Win98/2K/XP)                          Your dev box (Linux/macOS)
 ┌─────────────────────────────────┐      LAN      ┌────────────────────────────────┐
 │  retro_chat.exe  ──localhost──► │               │  retro_chat_daemon.py          │
 │                                 │               │  (pure network multiplexer)    │
 │  retro_agent.exe ◄──── TCP ─────┤───────────────┤         │                      │
 │   (chatproxy + status bus +     │   port 9898   │         ▼ /tmp/retro-chat/     │
 │    long-polling events)         │               │  inbox/*.json  outbox/*.json   │
 └─────────────────────────────────┘               │   status_outbox/*.json         │
                                                   │         │                      │
                                                   │         ▼                      │
                                                   │  retro_chat_brain.py           │
                                                   │  (Claude Agent SDK service)    │
                                                   │  full tools: Read, Bash, Grep, │
                                                   │  WebSearch + mcp__retro__* fleet│
                                                   └────────────────────────────────┘
```

The **brain** (`scripts/retro_chat_brain.py`) and the **daemon** both run as
`systemctl --user` services that auto‑start on boot — install once with
`bash scripts/install-chat-services.sh`. Full details: [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).

**Who answers** (0.17.0+): at start-up `retro_chat.exe` asks for **SPARK**
(DeepSeek, the default), the **RTX 5090** (a local model on the host's GPU) or
**Claude**; `:model`
changes it, `:model <id>` picks one backend by id. The pick rides on each
prompt as `[[backend:...]]`, which the daemon turns into the inbox file's
`"backend"` - see "A retro PC's pick" in
[`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).

Three threads run inside `retro_chat.exe`, each on its own socket:
- **`LOG_WAIT`** long-poller — streams response chunks with sub-100ms latency
- **`STATUS_WAIT`** long-poller — shows `[subagent: ...]` live activity in green
- A local spinner thread that animates `* Working... |/-\` with zero network traffic

Zero polling overhead. Zero CPU when idle. The kernel parks each socket in `recv()` until there's something to show.

### Running it, and what breaks

The chat spans three processes on two machines, so when "nothing comes back" it
helps to know where to look. Everything below was learned the hard way on the
fleet's slowest box (a 31 MB Pentium-1 running Win98).

```bash
bash scripts/chat_status.sh          # daemon? brain? claimed agents? pending prompts?
systemctl --user restart retro-chat-brain retro-chat-daemon
```

- **The box must be *claimed* by the daemon.** `chat_status.sh` lists claimed
  agents; if yours isn't there, nothing is polling its prompts and typing
  produces silence. Discovery probes the whole `/24` concurrently with an 8s
  per-host timeout — it used to be 1.5s, which quietly excluded the slow Win98
  box entirely.
- **Client slots.** `retro_chat.exe` holds **three** connections (command, log
  long-poll, status long-poll) and the daemon needs **two** more. The agent
  allows 10 (`MAX_CLIENTS`, raised from 4 in v1.22.0 — at 4 the daemon simply
  could not attach to a box running the chat locally, and operators got
  `ERR max connections reached`).
- **Win9x agents are single-threaded.** They're forced into multiplex mode
  (threaded TLS is unsafe there), so one thread serves every client and a
  blocking 30s long-poll would stall everyone else. Long-polls are clamped to
  1s in that mode; clients just re-issue.
- **Use `RESTART`, never `QUIT`.** Nothing supervises the agent on Win9x — the
  Run key only fires at logon — so a bare `QUIT` takes the box off the network
  until someone walks over to it. `RESTART` spawns a detached relaunch batch
  *before* stopping.
- **Queued tasks expire after 24h.** `scripts/retro_enqueue.py` queues work for
  a machine that's offline now; it runs when the box next appears. A stale
  `QUIT` once fired days later and killed an agent on reconnect.
- **Getting a log off a wedged box.** `retro_agent.exe -l <path>` redirects the
  agent log; point it at the share and you can read it from your dev box even
  when the agent is too busy to answer commands.

> [!NOTE]
> **Since agent 1.85.0** a Win9x long-poll no longer holds the agent's one
> thread: in multiplex mode it is parked in its client slot and answered by the
> select loop, so pollers no longer stall each other. The 1 s cap remains only
> as the bound on a blocking wait, which a parked poll never takes
> ([`agent/src/main.c`](../agent/src/main.c),
> [`agent/src/chatproxy.h`](../agent/src/chatproxy.h)).

> [!NOTE]
> **Since this was written:** the console takes slash commands (`/help`, `/clear`,
> `/model`, `/status` and `/quit` run in the client; `/btw` is answered at once,
> beside a running request; retro_chat 0.18.0), every chat shares one memory
> ([`scripts/README-knowledge.md`](../scripts/README-knowledge.md)), and the chat
> state survives a host reboot. The guarantees are in "Reliability" in
> [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).
