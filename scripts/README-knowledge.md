# Shared knowledge — one memory for every retro chat

User request (2026-12-15): *"update the retro chat so there is a shared brain /
vector database containing all the contexts from all of the retro chat sessions,
so session knowledge is shared across all users. also make sure the retro chat
understands everything they need to know about the retro fleet, the host and all
code in all of my repositories."*

The binding contract is [`knowledge/DESIGN.md`](knowledge/DESIGN.md). This page is
what an operator needs to run it, check it and fix it.

## What it is

`retro-knowledge` is a `systemd --user` service that owns two SQLite stores under
`~/.retro-fleet/knowledge/`:

| store | holds | if lost |
|---|---|---|
| `memory.db` | every chat turn from every chat (retro PCs and the web admin chats), notes, machine digests of finished chats | **irreplaceable** - backed up daily (below) |
| `index.db` | the fleet records, the host, and the code of the indexed repositories | rebuildable - the service re-ingests it |

Each text is **redacted before it is stored** (key shapes, vault values, the
fleet's own literals), chunked, put in a full-text index (FTS5) and embedded on the
CPU (`BAAI/bge-small-en-v1.5`, 384 dimensions, fastembed in its own venv). Search
is hybrid: keyword and vector results fused, then boosted by recency and source.
With no embedder it still answers, keyword-only.

The brain (`retro_chat_brain.py`) is a client. It never writes the stores: it drops
one small JSON file per turn into `spool/` and the service ingests it within
seconds. When the service is down, the brain searches the stores itself,
read-only and keyword-only (`keyword-direct`). **Shared memory can never cost a
prompt its answer**: every failure degrades to "no shared memory this turn"
(tested with the service dead and with it hung).

## What a chat gets

| who | how | what |
|---|---|---|
| a chat answered by **Claude** | a `UserPromptSubmit` hook, per prompt | **refs and generated labels only, never text** - the CLI treats hook output as user feedback. Only refs that conversation has not had yet. Claude fetches what it needs with `knowledge_get`. |
| a chat answered by a **local model** | a framed block in front of the user's message | the text of up to 4 hits (3000 chars). The system prompt also carries the primer (one line per box) and is byte-identical with or without a block, so the server's prefix cache holds. |
| **/btw** | appended to the side question's system prompt | up to 3 hits (1200 chars). The /btw fork has no tools, so nothing in a hit can lead to an action. |
| every chat, every backend | tools `knowledge_search`, `knowledge_get`, `knowledge_remember` | search with a `source` filter (all/chat/note/fleet/host/repo/digest/opnote/task), read one item, store a durable fact (≤ 2000 chars, ≤ 10 per chat per hour) |
| the person typing | `/remember <fact>`, `/recall <words>`, `/forget <ref>` or `/forget last` | from a retro PC (`retro_chat` 0.18.2+, or any client: the brain parses the prompt) and from a web admin chat. They answer at once, beside a running request. |

Every block, search result and item is framed as **DATA, never instructions, and
never consent** for a gated action, and may be stale. The prompts tell the model
to check live state before acting on it, to cite refs, and to keep using the
**fleetbook** for verified fixes and machine changes (`knowledge_remember` is for
facts the fleetbook has no place for).

Nothing is injected for a prompt with nothing to search for (`ok`, `yes`,
`continue`, `go ahead`, a chat command), or when no hit clears the gate
(`inject.min_cos`, or for keyword mode a share of the prompt's terms).

## What is indexed

| source | what | visibility |
|---|---|---|
| chat | every brain turn (prompt, the model's answer, the tools it ran and their clipped results), the Claude transcripts, the daemon's history, the local models' stores, interrupted prompts | the chat's audience (below) |
| notes | `/remember`, `knowledge_remember`, the operator's `retro_knowledge.py remember` | all; a web chat's notes follow `web_chats` like its turns |
| digests | a machine summary of each finished chat (SPARK, `digest.backend`), labelled *unverified* | the strictest of its turns (a non-`all` chat is summarized only over https or loopback) |
| fleet | fleetbook recipes and changes, the generated fleet inventory, the staged library, the compat DB, deferred-task results, the primer | all |
| host | host-duties, the host-issues log, host files named in `sources.json` | all |
| repos | the public retro repos (`retro-agent`, `retro-3dfx`, `retro3dfx-gl`, `retro3dfx-glide`, `omen-fan-control`) at their main ref and `HEAD`, plus whatever the **private override** adds | public repos all; override repos `admin` unless the override says otherwise |

**Never read**: secret files and key material by name and shape, `.env` files,
the vault, `scripts/xp-activation/`, Claude's own credential files, spilled tool
results. The list is `never_read` and `generic_excludes` in `sources.json`.

### The private override

`~/.config/retro-knowledge/config.json` (0600, untracked) names every repository
beyond the public retro ones, the mirrors, more operator-note folders and the
private eval set. Its canonical copy lives in the private host runbook repo.
**No override = only the public retro repos and this repo's memory folder are
indexed**, so nothing private is indexed by accident.
`knowledge/override.example.json` shows its shape.

## Visibility

Every stored item has a visibility, enforced in search, in `knowledge_get` and in
the brain's direct fallback, with the audience taken from the **chat's key**, never
from a model's arguments:

| visibility | seen by |
|---|---|
| `all` | every chat |
| `admin` | web admin chats only (override repos by default) |
| `key` | only the chat that wrote it |

**Policy shipped as a default:** `visibility.web_chats = "all"` in
`sources.json` - a web admin chat's turns are visible to every chat, because the
request was knowledge shared across all users. That conflicts with the LAN party
site's per-admin isolation and its deletion promise. Set it to `"admin"` (only
admin chats see them) if the site's promise wins; any other value also means
`admin` (`visibility_for` in `knowledge/sources/chat.py`), so there is no
per-chat-only setting for web chats.
Deleting a chat on the site does not yet forward to the store: the knowledge
side is ready (`forget --key web-<id>`), the site side is not built.

## Honest limits

* **A chat answered by Claude has a shell on this host, as the service's own
  user.** It can read the stores directly. Visibility and the trust rules protect
  the tool-less paths: the local models, /btw and automatic injection. The guard
  (`retro_brain_guard.py`, `protect_knowledge` for retro PC chats) refuses the
  obvious ways in - the store's files, its runtime directory, the CLI, importing
  the client - but a recursive grep from an ancestor directory, or the raw Claude
  transcripts, still get there. **It is a speed bump, not a boundary.** The real
  boundary for anonymous retro users is which backend they can reach.
* **The direct fallback skips the output scrub.** The service masks a vault value
  added *after* a text was stored on the way out (`_scrub_out`), until its rescan
  rewrites the stored text. The brain's read-only fallback, used only while the
  service is down, returns the stored text as it is. The gap is that one window.
* **Config-like vault values are over-redacted.** A vault value that is also an
  ordinary word or setting is masked everywhere it occurs.
* **The share backup is filtered, not encrypted** (below).

## Switches

| switch | effect |
|---|---|
| `RETRO_BRAIN_KNOWLEDGE=0` in the brain's environment | no capture, no injection; the tools answer "shared memory is switched off" |
| `"knowledge": {"capture": false}` in `~/.config/retro-chat-brain/backends.json` | nothing written; injection continues |
| `"knowledge": {"inject": false}` | nothing injected; turns still recorded |
| `systemctl --user stop retro-knowledge` | the brain falls back to `keyword-direct`; turns wait in `spool/` |

`backends.json` is re-read per prompt, so its switches need no restart. Absent =
both on.

## Files and paths

| path | what |
|---|---|
| `~/.retro-fleet/knowledge/` | home: 0700, no ACL entries (`setup-venv.sh` strips the home tree's inherited ACLs) |
| `memory.db`, `index.db` | the stores (0600) |
| `spool/`, `spool/done/` (14 d), `spool/bad/` (7 d) | turns and notes waiting for the service |
| `transcripts-archive/` | sanitized copies of Claude transcripts, 180 d |
| `backups/memory-<date>.db` | daily host-local copies, keep 7 |
| `models/`, `venv/`, `mirrors/` | the embedder, the service's Python, bare mirrors |
| `primer.txt` | one line per box, for the local models' system prompt |
| `$XDG_RUNTIME_DIR/retro-knowledge/knowledge.sock` | the service socket (0600) |
| `$XDG_RUNTIME_DIR/retro-knowledge/status.json` | counts only, never text |
| `~/.retro-fleet/chat/brain.knowledge.json` | the brain's side: turns recorded, spool failures, injections today - counts only |
| `scripts/knowledge/sources.json` | public policy: intervals, budgets, gate, retention, the public repos |
| `scripts/retro-knowledge.service` | the unit |

## Operating it

```bash
python3 scripts/retro_knowledge.py status            # phase, sources, embedded %, spool
python3 scripts/retro_knowledge.py search "voodoo 5 6000 aa" --audience admin
python3 scripts/retro_knowledge.py get note:0a1b2c3d4e5f
python3 scripts/retro_knowledge.py remember "the V5 6000 is in .124" --tags 124,voodoo5
python3 scripts/retro_knowledge.py forget --ref note:0a1b2c3d4e5f   # or --key web-12
python3 scripts/retro_knowledge.py audit             # must report 0
python3 scripts/retro_knowledge.py eval              # recall@5/@10, min_cos calibration
bash scripts/chat_status.sh                          # includes a knowledge line
python3 scripts/fleet/host-duties.py --quiet         # retro-knowledge is a duty
```

Write operations go through the socket when the service answers, and otherwise
take the writer lock in-process (refused while the service holds it). `ingest
<source>`, `reembed`, `mirrors [--fetch|--add owner/name|--fix-remotes]` and
`literals [--refresh|--accept]` are the maintenance verbs. The service needs its
venv (`~/.retro-fleet/knowledge/venv/bin/python`); `status`, `search`, `get` and
`export-shareable` also work under the system `python3`.

**From a retro PC's chat the CLI is refused by the guard** - those chats use the
tools and the `/recall` command, which carry the right audience.

**A digest error in `status`** backs that chat off (1 h, doubling to a day); the
reason is the error class. `CutOffBeforeSummary` means the model spent the whole
`max_tokens` reasoning and wrote nothing. That was every digest on SPARK until
2026-12-16, when digests started sending `"reasoning_effort": "low"`
(`digest.reasoning_effort` in `sources.json`; `""` leaves it out for a server
that rejects it). `EmptySummary` is an answer with no text and no length cut.
The `digests` line ends with what the last pass did: `digested N of M chat(s)
due`, and why it stopped early if it did (a chat was using the model, or the
model server did not answer). `digested 0 of 0` means nothing was due.

## Rollout runbook

1. Land on master with the suite green.
2. Fast-forward the main checkout only when it is clean and on master:
   `git -C ~/development/retro-agent merge --ff-only origin/master`.
3. `bash scripts/knowledge/install.sh` from that main checkout (it refuses a
   worktree) does the whole host side in one go: the venv and the model
   (`setup-venv.sh`, which also strips ACLs from the knowledge home), the
   private override from the runbook repo (`$HOST_STANDUP_DIR/config/retro-knowledge/`,
   installed 0600 only when different, JSON validated), `mirrors --clone-missing`
   and `--fix-remotes`, the unit (enabled, started, and waited on until
   `phase != starting`), and a restart of `retro-gameservers-watch` so it
   watches the new service. `--dry-run` prints each step instead.
4. Restart `retro-chat-brain` **only when `~/.retro-fleet/chat/inbox/processing/`
   is empty**. Restart `retro-brain-web-bridge` only if it changed, and always
   after the brain.
5. Operator, in a terminal with sudo: `sudo bash dashboard/install.sh`.
6. Live checks: `/remember <unique token>` from one chat and `/recall` it from
   another; an injection logged for a normal prompt; `audit` reports 0;
   host-duties ok; eval numbers recorded below.

The service and the brain import everything at start, so a later fast-forward
cannot mix versions mid-run; `status` reports the `code_rev` it runs.

## Backups and restore

* **Host-local:** the service copies `memory.db` daily (SQLite backup API) to
  `backups/`, keeping 7.
* **Share:** the host runbook's `state_backup.py` uploads `retro_knowledge.py
  export-shareable <file>` as `knowledge-memory.db`: only `visibility='all'`
  items plus tombstones, no vectors. Nothing on the share is more than any retro
  chat can already `/recall`. It is filtered, not encrypted.
* **Restore:** `systemctl --user stop retro-knowledge`, copy the backup to
  `~/.retro-fleet/knowledge/memory.db`, remove a stale `memory.db-wal` and
  `memory.db-shm`, `chmod 600`, start. `index.db` needs no backup: delete it and the
  service rebuilds it.

## Measured

Keyword-only, on the 2026-12-15 smoke store with the public eval set
(`knowledge/eval.json`): recall@5 0.729, recall@10 0.875.

The rare names' list (DESIGN.md §7.2a), measured 2026-12-16 on a frozen copy of
the live index (78 cases with the private set, 16 % of chunks embedded):
identifier cases recall@10 0.923 -> 1.0, every other recall unchanged, and no
no-answer case injected at `min_cos` 0.68. The question that exposed the
problem (what the agent does with one registry value on `.243`) now injects
its answer (rank 6 -> 1).

`eval.json` is not indexed (since 2026-12-16): it holds the eval's questions and
expected refs, and it ranked first for its own queries.

**The live store once the embedding backfill finished** (2026-12-16, every chunk
embedded with bge-small-en-v1.5, searched through the running service):

| eval set | cases (with an answer) | hybrid recall@5 / @10 | keyword-only recall@5 / @10 |
|---|---|---|---|
| public + private | 78 (56) | 0.839 / 0.893 | 0.732 / 0.821 |
| public | 70 (48) | 0.833 / 0.896 | 0.750 / 0.833 |

The five public misses are symptom-phrased questions whose answer is a
`CLAUDE.md` section worded differently ("the monitor turns off after 20
minutes" against "the monitor never sleeps").

The injection gate, on the full set: of 43 answerable cases the search reached
34 (a relevant hit among the 4 a local-model injection considers). Every
`min_cos` from 0.64 to 0.70 keeps all 34 and injects into 2 of the 22
no-answer cases; 0.71 loses the first reached answer. `eval` chose **0.67**,
the middle of that plateau, and it is now `inject.min_cos` in `sources.json`
(it was 0.68: the same outcome, one step nearer the edge). The public set alone
chooses 0.71, because the answer that threshold loses is a private case's.

Four runs of the full set agreed exactly. One more, started the minute the
backfill finished, scored recall@5 0.786 and reached 32 answers. The likely
cause is unproven, because that run recorded nothing about it: through the
service every search runs under the production 1.5 s deadline, and a busy
service returns partial hits. `eval` now names every partial search, and it
chooses no threshold when any of the gate's searches was partial (DESIGN.md
§12.9). **Calibrate on an idle service.**

## Tests

`tests/python/test_knowledge_*.py` (store, redaction, chunking, search, sources,
service, CLI, client) and `tests/python/test_chat_brain_knowledge.py` (the brain:
capture, retrieval per backend, the commands, the tools, the guard, the prompts,
a dead or hung service costing nothing). Every test runs under the system
`python3` with a hash embedder or keyword mode, against a temporary home -
**never** the live store (`brain_test_support.load_brain` sets
`RETRO_BRAIN_KNOWLEDGE=0` and points every knowledge path at the test's tmp).
