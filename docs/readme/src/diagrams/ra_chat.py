"""ra-chat: Retro Chat end to end - a prompt typed on a retro PC, answered on the host.

One figure for the README's "Retro Chat and the brain" section, in three bands:

* A retro PC: retro_chat.exe, the console client (it runs /help, /clear,
  /model, /status and /quit itself and sends /btw, /stop and /new to the brain),
  over three loopback connections to the agent's chat bus - one prompt slot, a
  response log and a status sequence (agent/shared/chatcore.c); DOSCHAT.EXE
  carries the same engine on a DOS box.
* The dev host, chat: retro-chat-daemon claims every box over TCP 9898 and puts
  each prompt on disk in inbox/ before it takes the next; retro-chat-brain moves
  it queued -> processing, answers through one of its backends (DeepSeek on
  SPARK by default, Claude the fallback) and its mcp__retro__* fleet tools,
  and deletes it only when the answer is done; the daemon sends the answer
  back once, in order.
* The dev host, memory: every turn to retro-knowledge through spool/, searched
  for every prompt; the fleetbook of fixes, searched before diagnosing; the
  deferred task queue, drained when a box connects.

Every label cites the facts it rests on: data/ra-chat.json, each fact a file, a
line and a verbatim quote in this repository. The build checks every quote,
refuses a label showing a number that is not a number of its cited quotes, and
refuses a fact that no label cites.

    python3 docs/readme/src/build.py --only ra_chat
    python3 docs/readme/src/render.py ra-chat
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import TYPE, Figure, columns

DATA = 'ra-chat'

BAND_X, BAND_W = 32, 936
IN_X, IN_W = 48, 904
COLS = columns(3, 32, IN_X, IN_W)            # [(48, 280), (360, 280), (672, 280)]
BAND_TOP, BAND_PAD, BAND_GAP = 40, 16, 40

_NUM = re.compile(r'\d+')


class Facts:
    """The rows of data/ra-chat.json: checked, cited, all drawn."""

    def __init__(self):
        self.rows = {}
        for row in rows_of(DATA, figure=DATA):
            fid = row.get('id')
            if not fid or fid in self.rows:
                raise DataError('%s: fact id %r is missing or repeated' % (DATA, fid))
            if not verify_quote(row):
                raise DataError('%s fact %r: the quote %r is not at %s:%s (within 3 lines)'
                                % (DATA, fid, row['quote'], row['file'], row['line']))
            self.rows[fid] = row
        self.cited = set()

    def __call__(self, text, *ids):
        """`text` (a str or a list of lines), once every fact it cites exists and every
        number in it is a number of one of their quotes."""
        shown = ' '.join(text) if isinstance(text, (list, tuple)) else text
        allowed = set()
        for i in ids:
            if i not in self.rows:
                raise DataError('label %r cites unknown fact %s' % (shown, i))
            allowed.update(_NUM.findall(str(self.rows[i]['quote'])))
            self.cited.add(i)
        for n in _NUM.findall(shown):
            if n not in allowed:
                raise DataError('label %r shows %s, which is not a number of its cited quotes '
                                '(%s)' % (shown, n, ', '.join(ids) or 'none'))
        return list(text) if isinstance(text, (list, tuple)) else text

    def check_all_cited(self):
        unused = sorted(set(self.rows) - self.cited)
        if unused:
            raise DataError('%s holds facts no label cites: %s' % (DATA, ', '.join(unused)))


def _ceil4(v):
    return int(math.ceil(v / 4.0 - 1e-9)) * 4


def need_h(lines):
    """A node's height for a title and `lines` of detail (as r3_tests and ra_tests)."""
    tsize, dsize = TYPE['node_title'][0], TYPE['node_detail'][0]
    block = 0.72 * tsize + 20 + 18 * (len(lines) - 1) + 0.22 * dsize
    return _ceil4(block + 16 + 4)


def pad(rows):
    """Pad every detail list of a row to the row's longest, so its titles share a baseline."""
    n = max(len(d) for _, d, _ in rows)
    return [(t, list(d) + [''] * (n - len(d)), r) for t, d, r in rows]


def band(f, top, rows, label):
    """A full-width band of one row of three nodes; returns (group, nodes)."""
    h = need_h(rows[0][1])
    y = top + BAND_TOP
    g = f.group(BAND_X, top, BAND_W, BAND_TOP + h + BAND_PAD, label)
    nodes = [f.node(x, y, w, h, t, d, role=r) for (x, w), (t, d, r) in zip(COLS, rows)]
    return g, nodes


def ra_chat():
    c = Facts()
    f = Figure(
        'ra-chat',
        title='Retro Chat: from a retro PC to the brain and back',
        subtitle=c('Through the box\'s own agent to the daemon and the brain - and the memory '
                   'every chat shares', 'brain_loop', 'kn_spool'),
        source='Sources: scripts/README-chat-brain.md, scripts/README-knowledge.md, '
               'agent/shared/chatcore.h, agent/doschat/README.md and CLAUDE.md; a file, line '
               'and quote per label in docs/readme/src/data/ra-chat.json.', logo=None)
    leg = f.legend([('ai', 'Chat and the brain'), ('agent', 'Agent and fleet'),
                    ('neutral', 'Files on the host')], y=108, kind='node')

    # ---- band A: a retro PC ---------------------------------------------------------------
    box = pad([
        (c('DOSCHAT.EXE', 'doschat_same'),
         c(['the same chat engine in one', 'real-mode DOS exe; the daemon',
            'claims a DOS box like any other'], 'doschat_same', 'doschat_claimed'), 'agent'),
        (c('retro_chat.exe', 'client_cmds'),
         c(['the console client, over three', 'loopback connections: /help,',
            '/clear, /model, /status and /quit', 'run here; /btw, /stop and /new',
            'go to the brain'], 'client_cmds', 'client_btw', 'three_conns'),
         'ai'),
        (c("The agent's chat bus", 'chatcore'),
         c(['one prompt slot, a response log', 'and a status sequence',
            '(agent/shared/chatcore.c)'], 'chatcore'), 'agent'),
    ])
    top_a = _ceil4(leg.y2 + 24)
    ga, na = band(f, top_a, box, c('A retro PC', 'chatcore'))
    f.edge([na[1].right, na[2].left], arrow='both')   # the gap is too narrow for a label

    # ---- band B: the dev host, chat -------------------------------------------------------
    chat = pad([
        (c('retro-chat-brain', 'brain_loop'),
         c(['one Agent SDK session per box:', 'DeepSeek on SPARK by default,',
            'Claude the fallback; the fleet', 'tools reach the boxes over 9898'],
           'brain_loop', 'spark_default', 'fallback', 'tools', 'protocol', 'agent_port'),
         'ai'),
        (c('inbox/ and outbox/', 'queued'),
         c(['inbox/ -> queued/ -> processing/;', 'a prompt is deleted only when',
            'its answer is done; the answer', 'and live status come back'],
           'queued', 'deleted_done', 'status_outbox'), 'neutral'),
        (c('retro-chat-daemon', 'daemon_order'),
         c(['claims every box; each prompt', 'is on disk before the next is',
            'taken; one sender per box, so', 'answers arrive once, in order'],
           'daemon_inbox', 'daemon_order', 'daemon_append2'), 'ai'),
    ])
    top_b = ga.y2 + BAND_GAP
    gb, nb = band(f, top_b, chat, c('The dev host · chat', 'brain_loop'))
    f.edge([(na[2].cx, na[2].y2), (na[2].cx, nb[2].y)],
           label=c('TCP 9898', 'agent_port'), label_at=(na[2].cx, ga.y2 + BAND_GAP / 2),
           arrow='both')
    # prompts flow right to left and answers back; the node texts say which is which
    # (a 32-unit gap is too narrow for a label pill)
    f.edge([nb[2].left, nb[1].right], arrow='both')
    f.edge([nb[1].left, nb[0].right], arrow='both')

    # ---- band C: the dev host, memory and queued work ---------------------------------------
    mem = pad([
        (c('retro-knowledge', 'kn_spool'),
         c(['every turn, through spool/;', 'searched for every prompt',
            '(SQLite FTS5 + 384-d vectors);', 'a keyword fallback if it is down'],
           'kn_spool', 'kn_embed', 'kn_fallback'), 'ai'),
        (c('Fleetbook', 'fb_db'),
         c(['reusable fixes and a change', 'log per machine, searched', 'before diagnosing'],
           'fb_db', 'fb_before'), 'ai'),
        (c('Deferred task queue', 'tasks_drain'),
         c(['commands for a box that is off,', 'run when it next connects;',
            'expired after 24 h'], 'tasks_drain', 'tasks_path', 'tasks_expire'), 'agent'),
    ])
    top_c = gb.y2 + BAND_GAP
    gc, nc = band(f, top_c, mem, c('Memory and queues', 'kn_spool'))
    gap_bc = gb.y2 + BAND_GAP / 2
    kn_x = nb[0].x + 0.75 * nb[0].w              # right of the band's label
    f.edge([(kn_x, nb[0].y2), (kn_x, nc[0].y)], arrow='both')     # every turn in, recall out
    fb_x = nb[0].x + 0.92 * nb[0].w
    f.edge([(fb_x, nb[0].y2), (fb_x, gap_bc), (nc[1].cx, gap_bc), (nc[1].cx, nc[1].y)],
           arrow='both')
    f.edge([(nb[2].cx, nb[2].y2), (nb[2].cx, nc[2].y)],
           label=c('on (re)connect', 'tasks_drain'), label_at=(nb[2].cx, gap_bc))

    # ---- the screen-reader description ---------------------------------------------------------
    f.note(c('On a retro PC, retro_chat.exe is the console client: it runs /help, /clear, '
             '/model, /status and /quit itself and sends /btw, /stop and /new to the brain, over '
             'three loopback connections to the agent’s chat bus - one prompt slot, a '
             'response log and a status sequence. DOSCHAT.EXE carries the same engine in a '
             'real-mode DOS exe, and the daemon claims a DOS box like any other.',
             'client_cmds', 'client_btw', 'three_conns', 'chatcore', 'doschat_same',
             'doschat_claimed'))
    f.note(c('On the dev host, retro-chat-daemon claims every box over TCP 9898, writes each '
             'prompt to inbox/ before it takes the next, and sends each box’s answers back '
             'once and in order, merging answer chunks. retro-chat-brain moves a prompt from '
             'inbox/ to queued/ to processing/ and deletes it only when its answer is done; it '
             'answers with DeepSeek on SPARK by default and Claude as the fallback - Claude with '
             'the full toolset, a local model with the fleet tools only - and its fleet tools '
             'reach the boxes over TCP 9898.',
             'agent_port', 'daemon_inbox', 'daemon_order', 'merge', 'queued', 'deleted_done',
             'spark_default', 'fallback', 'kinds', 'local_tools', 'tools', 'protocol'))
    f.note(c('Every turn goes through spool/ to retro-knowledge, searched for every prompt '
             '(SQLite FTS5 and 384-dimension vectors, with a read-only keyword search when the '
             'service is down); the fleetbook of reusable fixes is searched before the brain '
             'diagnoses anything; and the deferred task queue runs commands for a box that was '
             'off when it next connects, expiring after 24 hours.',
             'kn_spool', 'kn_embed', 'kn_fallback', 'fb_db', 'fb_before', 'tasks_drain',
             'tasks_expire'))
    c.check_all_cited()
    return f


FIGURES = [ra_chat]
# No charts, so no table twins.
