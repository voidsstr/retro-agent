"""ra-fleet: the fleet's architecture - one agent on every box, the services on one host.

Three machines, top to bottom: the NAS share the agent updates itself and its
games from, a fleet box (the agent and the chat client on its console), and
the dev host (the chat daemon and brain, their memory and task queue, and the
services that keep the fleet running). Every arrow is a real port, command or
file.

Every label cites the facts it rests on: data/ra-fleet.json, each fact a file,
a line and a verbatim quote. Building the figure checks every quote against
its file (build.verify_quote), refuses a drawn number that none of the label's
cited quotes contains - so a port or an interval cannot drift from the code
that sets it - and refuses a fact that no label cites.

    python3 docs/readme/src/build.py --only ra_fleet
    python3 docs/readme/src/render.py ra-fleet
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import Figure, TYPE, text_width

DATA = 'ra-fleet'

# ---------------------------------------------------------------------------
# Facts: every label passes through cite()
# ---------------------------------------------------------------------------

_FACTS = {}
_CITED = set()


def _facts():
    if not _FACTS:
        for row in rows_of(DATA, key='facts'):
            fid = row.get('id')
            if not fid or fid in _FACTS:
                raise DataError('%s: fact id %r is missing or repeated' % (DATA, fid))
            if not verify_quote(row):
                raise DataError('%s fact %r: the quote %r is not at %s:%s (within 3 lines)'
                                % (DATA, fid, row['quote'], row['file'], row['line']))
            _FACTS[fid] = row
    return _FACTS


def cite(text, *ids):
    """`text`, once every fact it cites exists and every number in it is in one of their quotes."""
    facts = _facts()
    unknown = [i for i in ids if i not in facts]
    if unknown:
        raise DataError('label %r cites unknown fact(s) %s' % (text, ', '.join(unknown)))
    quotes = ' '.join(facts[i]['quote'] for i in ids)
    for number in re.findall(r'\d+', text):
        if number not in quotes:
            raise DataError('label %r shows %s, which none of its cited quotes (%s) contains'
                            % (text, number, ', '.join(ids) or 'none'))
    _CITED.update(ids)
    return text


def _all_cited():
    unused = sorted(set(_facts()) - _CITED)
    if unused:
        raise DataError('%s holds facts no label cites: %s - cite them or delete them'
                        % (DATA, ', '.join(unused)))


def node(f, box, role, title, lines):
    """A node whose title and every detail line carry their own citations.

    title: (text, *fact ids); lines: [(text, *fact ids), ...].
    """
    x, y, w, h = box
    return f.node(x, y, w, h, cite(*title), [cite(*line) for line in lines], role=role)


# ---------------------------------------------------------------------------
# Layout: three bands - the share, a fleet box, the dev host
# ---------------------------------------------------------------------------

# The colour key sits top-left under the header (y=108), as in every figure; the
# bands start 40 below it.

# Band A - the NAS share (over the agent).
NAS_GROUP = (32, 148, 608, 144)
NAS = (56, 188, 560, 88)
A_GAP_Y = 316                       # centre of the gap between bands A and B
SHARE_X = (392, 496, 600)           # auto-update, GAMESYNC, HWPROFILE (clear of the box label)

# Band B - a fleet box.
BOX_GROUP = (32, 340, 936, 164)
AGENT = (56, 380, 560, 108)
CHAT = (728, 388, 216, 92)
B_GAP_Y = 528                       # centre of the gap between bands B and C
TCP_X, UDP_X, TOOLS_X = 176, 280, 520   # clear of the host label, under the agent

# Band C - the dev host.
HOST_GROUP = (32, 552, 936, 548)
DAEMON = (56, 592, 280, 108)
BRAIN = (436, 592, 508, 108)
QUEUE = (56, 748, 280, 88)
FLEETBOOK = (436, 748, 236, 88)
MEMORY = (696, 748, 248, 88)
DUTIES_GROUP = (56, 868, 888, 216)
DUTY_TOP, DUTY_H, DUTY_GAP = 908, 72, 16


def ra_fleet():
    f = Figure(
        'ra-fleet',
        title='The fleet: one agent per box, one host behind them',
        desc='How the host finds each box, chats through it, queues work for it and keeps it '
             'current.',
        subtitle='How the host finds each box, chats through it, queues work for it and keeps it '
                 'current',
        source='Source: every label cites a file and line in docs/readme/src/data/ra-fleet.json '
               '(frameproto.h, autoupdate.c, handlers.c, the systemd units, '
               'scripts/README-chat-brain.md, dashboard/README.md); the build checks each quote.', logo=None)

    f.legend([('agent', 'Agent and fleet'), ('ai', 'AI and chat'),
              ('neutral', 'Games, Windows, files')], y=108, kind='node')

    # ---- band A: the share ---------------------------------------------
    f.group(*NAS_GROUP, 'NAS · SMB share')
    nas = node(f, NAS, 'neutral', ('\\\\NAS\\files', 'update-path', 'hw-path'), [
        ('Retro Automation: retro_agent.exe (latest) + its .ver, written last',
         'update-path', 'mk-latest', 'mk-ver'),
        ('Games-Library: every staged title, for the boxes that can run it',
         'gs-library', 'gate-only'),
        ("fleet-inventory\\<host>.json: each box's own hardware record",
         'hw-path', 'hw-every-start'),
    ])

    # ---- band B: a fleet box -------------------------------------------
    f.group(*BOX_GROUP, cite('Every fleet box · Win9x / XP / 7', 'fleet-os'))
    agent = node(f, AGENT, 'agent', ('retro_agent.exe', 'agent-tcp'), [
        ('TCP 9898 framed protocol, AUTH first · TCP 9897 alternate listener',
         'agent-tcp', 'frame-format', 'auth-first', 'agent-alt'),
        ('UDP 9899 discovery broadcast every 30 s', 'agent-udp', 'discovery-30s'),
        ('drives the PC: EXEC, LAUNCH, SCREENSHOT, UICLICK, REGREAD',
         'cmd-exec', 'cmd-launch', 'cmd-screenshot', 'cmd-uiclick', 'cmd-regread'),
        ('checks the share 15 s after start; updates only to a newer .ver',
         'update-15s', 'update-ver', 'update-refuse'),
    ])
    chat = node(f, CHAT, 'ai', ('retro_chat.exe', 'chat-client'), [
        ('Claude Code-style chat', 'chat-client'),
        ('long-polls the agent', 'chat-logwait', 'chat-statuswait'),
        ('updated from the share', 'update-chat'),
    ])
    f.edge([agent.port('right', (chat.cy - agent.y) / agent.h), chat.left],
           label=cite('localhost', 'chat-localhost'), arrow='both')

    # share <-> agent: the build and the games come down, the record goes up
    for x, label, ids, down in zip(SHARE_X,
                                   ('auto-update', 'GAMESYNC', 'HWPROFILE'),
                                   (('update-ver', 'update-path'), ('cmd-gamesync', 'gs-library'),
                                    ('cmd-hwprofile', 'hw-json')),
                                   (True, True, False)):
        pts = [(x, nas.y2), (x, agent.y)]
        f.edge(pts if down else pts[::-1], label=cite(label, *ids), label_at=(x, A_GAP_Y))

    # ---- band C: the dev host ------------------------------------------
    host = f.group(*HOST_GROUP, 'Dev host')
    ip = cite('Linux', 'host-ip')
    ip_w = math.ceil(text_width(ip, *TYPE['badge']) + 22)
    f.badge(host.x2 - 24 - ip_w, host.y + 12, ip)

    daemon = node(f, DAEMON, 'ai', ('retro-chat-daemon', 'daemon-bridge'), [
        ('LAN bridge: claims each box', 'daemon-bridge'),
        ('found by probe or UDP 9899', 'daemon-probe', 'daemon-udp-claim'),
        ('PROMPT_WAIT, LOG_APPEND2', 'daemon-promptwait', 'daemon-logappend2'),
        ('',),          # levels the title with the brain's four-line node beside it
    ])
    brain = node(f, BRAIN, 'ai', ('retro-chat-brain', 'brain-sdk'), [
        ('Claude Agent SDK: one worker per box, prompts in order',
         'brain-sdk', 'brain-worker', 'brain-order'),
        ('Claude: the full tool suite + mcp__retro__* fleet tools',
         'brain-claude-full', 'brain-tools'),
        ('a local model: the fleet tools only', 'brain-local'),
        ('a prompt is kept until its answer is done', 'brain-kept'),
    ])
    queue = node(f, QUEUE, 'agent', ('Deferred task queue', 'queue-what'), [
        ('commands for a box that is off,', 'queue-what'),
        ('run when it next connects,', 'queue-when'),
        ('or expire after 24 h', 'queue-24h'),
    ])
    fleetbook = node(f, FLEETBOOK, 'ai', ('Fleetbook', 'fb-memory'), [
        ('SQLite: fix recipes and', 'fb-sqlite', 'fb-recipes'),
        ('a change log per machine', 'fb-changes'),
        ('',),          # levels the title with the three-line queue in this row
    ])
    memory = node(f, MEMORY, 'ai', ('Shared memory', 'mem-service'), [
        ('retro-knowledge: chat turns,', 'mem-service', 'mem-turns'),
        ('searched for every prompt', 'mem-retrieval'),
        ('',),
    ])

    # box <-> host
    f.edge([(TCP_X, agent.y2), (TCP_X, daemon.y)], label=cite('TCP 9898', 'agent-tcp'),
           arrow='both', label_at=(TCP_X, B_GAP_Y))
    f.edge([(UDP_X, agent.y2), (UDP_X, daemon.y)], label=cite('UDP 9899', 'agent-udp'),
           label_at=(UDP_X, B_GAP_Y))
    f.edge([(TOOLS_X, brain.y), (TOOLS_X, agent.y2)],
           label=cite('mcp__retro__* tools', 'brain-tools', 'brain-via-protocol'),
           label_at=(TOOLS_X, B_GAP_Y))

    # the chat pipeline on the host
    f.edge([(daemon.x2, daemon.cy - 18), (brain.x, daemon.cy - 18)],
           label=cite('inbox/', 'daemon-inbox-outbox', 'daemon-promptwait'))
    f.edge([(brain.x, daemon.cy + 18), (daemon.x2, daemon.cy + 18)],
           label=cite('outbox/', 'daemon-inbox-outbox'))
    f.edge([queue.top, daemon.bottom], label=cite('on (re)connect', 'queue-drain'))
    f.edge([(fleetbook.cx, brain.y2), fleetbook.top],
           label=cite('search · log', 'fb-search', 'fb-record'), arrow='both')
    f.edge([(memory.cx, brain.y2), memory.top],
           label=cite('turns · recall', 'mem-turns', 'mem-retrieval'), arrow='both')

    # the fleet duties
    f.group(*DUTIES_GROUP, 'Fleet duties')
    cols = f.columns(3, x=DUTIES_GROUP[0] + 16, w=DUTIES_GROUP[2] - 32)
    duties = [
        ('agent', ('Favourites agent', 'gi-what'), [
            ('retro-gameindex, every 300 s:', 'gi-300'),
            ('live servers into favourites', 'gi-what')]),
        ('neutral', ('Game-server watchdog', 'gsw-what'), [
            ('retro-gameservers-watch:', 'gsw-what'),
            ('every 20 s, restarts what died', 'gsw-20', 'gsw-restart')]),
        ('neutral', ('DOS catalog bridge', 'dos-what'), [
            ('retro-dosgames-http on :8181', 'dos-unit'),
            ('DOS games over HTTP', 'dos-what')]),
        ('agent', ('PXE server', 'pxe-ports'), [
            ('retro-pxe: UDP 67, 69, 4011', 'pxe-ports'),
            ('network-installs Windows XP', 'pxe-xp')]),
        ('agent', ('Login-screen status wall', 'dash-gdm'), [
            ('retro-dashboard-collector:', 'dash-gdm'),
            ('AUTH to :9898 every 45 s', 'dash-auth', 'dash-45s')]),
        ('ai', ('ollama · RTX 5090', 'ollama-5090'), [
            ("the capability gate's qwen3:14b", 'ollama-model', 'ollama-gate'),
            ("and one of the brain's backends", 'ollama-brain')]),
    ]
    for i, (role, title, lines) in enumerate(duties):
        cx, cw = cols[i % 3]
        y = DUTY_TOP + (i // 3) * (DUTY_H + DUTY_GAP)
        node(f, (cx, y, cw, DUTY_H), role, title, lines)

    # the screen-reader description: cited like every drawn label
    f.note(cite('A fleet box runs retro_agent.exe, which listens on TCP 9898 (and 9897), '
                'announces itself on UDP 9899 and drives the PC; retro_chat.exe on the same '
                'box talks to it over localhost.',
                'agent-tcp', 'agent-alt', 'agent-udp', 'chat-localhost'))
    f.note(cite('The agent pulls a newer build (retro_agent.exe and its .ver) and the staged '
                'games from the NAS share, and writes its own hardware record there.',
                'update-ver', 'gs-library', 'hw-every-start'))
    f.note(cite('On the dev host, retro-chat-daemon claims each box and passes prompts and '
                'answers through inbox and outbox files to retro-chat-brain, which answers with '
                'its tools, operates the boxes over TCP 9898 and uses the fleetbook and the '
                'shared memory; the daemon also runs the deferred task queue when a box '
                'connects.',
                'daemon-bridge', 'daemon-inbox-outbox', 'brain-tools', 'agent-tcp', 'fb-memory',
                'mem-service', 'queue-drain'))
    f.note(cite('The fleet duties on the host: the favourites agent, the game-server watchdog, '
                'the DOS catalog bridge, the PXE server, the login-screen status wall and ollama '
                'on the RTX 5090.',
                'gi-what', 'gsw-what', 'dos-what', 'pxe-ports', 'dash-gdm', 'ollama-5090'))
    _all_cited()
    return f


FIGURES = [ra_fleet]
