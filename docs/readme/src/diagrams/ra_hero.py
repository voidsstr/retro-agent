"""ra-hero - the retro-agent README's hero: the whole project on one card.

Three bands, read top to bottom, each a machine or a layer:

  1. the Linux dev host (chat brain and its models, chat daemon, fleet
     services, game servers, PXE imaging) and the NAS share (the staged-game
     library, agent builds, the XP install image);
  2. the fleet: one C agent on every box, the boxes it runs on (a Pentium 166
     on Windows 98 SE to a Core i5 on Windows 7) and the DOS lane;
  3. the clean-room 3dfx driver stack on .124's Voodoo 5 6000.

Edges carry what crosses between them: TCP 9898 to every agent, LAN play to
the game servers, PXE boot, SMB from the share, and the box that holds the
driver stack.

EVERY STRING IS DATA. The labels live in data/ra-hero.json, each row with the
file, line and verbatim quote it comes from (and an `also` list where a label
needs more than one source). Building the figure checks every quote: one that
has moved a few lines still passes (verify_quote's window), one that has moved
further passes when the same text is still in the same file, and one that is
gone fails the build - the label has lost its source.

    python3 docs/readme/src/build.py --only ra_hero
    python3 docs/readme/src/render.py ra-hero
"""

import os

from build import REPO, DataError, load_data, verify_quote
from svgkit import Figure

DATA = 'ra-hero'

PAD = 12            # group padding (the kit's default inner() pad is 16)
LABEL_TOP = 40      # a group's first row starts this far below its top
ROW_GAP = 40        # between the host's two rows (room for the brain <-> daemon edge)
BAND_GAP = 56       # between bands: room for the labelled edges that cross them
HOST_COL = 208      # the dev host's three columns
COL_GAP = 16
NODE_H = 72         # a title and two detail lines
CHAIN_W = 204       # the driver stack's four layers
CHAIN_GAP = 32
CHAIN_H = 64
BADGE_H = 24


def _normalised(text):
    return ' '.join(text.split())


def _check_source(rid, src):
    """Raise DataError unless the quote is still in its file (see the module doc)."""
    if not all(src.get(k) for k in ('file', 'line', 'quote')) or not isinstance(src['line'], int):
        raise DataError('%s row %r: a source needs file, line and quote: %r' % (DATA, rid, src))
    if verify_quote(src):
        return
    path = os.path.join(REPO, src['file'])
    if os.path.exists(path):
        with open(path, encoding='utf-8', errors='replace') as fh:
            if _normalised(src['quote']) in _normalised(fh.read()):
                return                      # the line moved; the claim is still there
    raise DataError('%s row %r: the quote %r is no longer in %s - re-source the label'
                    % (DATA, rid, src['quote'][:60], src['file']))


def _rows():
    """{id: row} from data/ra-hero.json, every source of every row checked."""
    rows = load_data(DATA)['rows']
    out = {}
    for row in rows:
        rid = row.get('id')
        if not rid or rid in out:
            raise DataError('%s: every row needs a unique id (%r)' % (DATA, rid))
        for src in [row] + list(row.get('also', [])):
            _check_source(rid, src)
        out[rid] = row
    return out


def _describe(d):
    """The screen-reader description, composed from the same rows the figure draws."""
    def say(rid):
        r = d[rid]
        detail = '; '.join(r.get('detail') or [])
        return '%s (%s)' % (r['title'], detail) if detail else r['title']

    def group(rid, ids):
        return '%s: %s.' % (d[rid]['text'], ', '.join(say(i) for i in ids))

    edges = ', '.join(d[i]['label'] for i in ('edge-brain-daemon', 'edge-tcp', 'edge-lan',
                                                 'edge-pxe', 'edge-smb'))
    return ' '.join([
        '%s.' % d['subtitle']['text'],
        'Top band - ' + group('group-host', ('brain', 'services', 'daemon', 'games', 'pxe')),
        group('group-nas', ('library', 'builds')),
        'Edges between the bands: %s.' % edges,
        'Middle band - ' + group('group-fleet', ('agent', 'pc-98', 'pc-xp', 'pc-7', 'pc-dos')),
        'The Windows XP box %s holds the bottom band - %s' % (
            d['edge-124']['label'], group('group-3dfx', ('icd', 'glide', 'kmd', 'board'))),
        'Also: %s.' % ', '.join(d[i]['text'] for i in ('badge-doom3', 'badge-ddglide',
                                                       'badge-panel', 'badge-vintage')),
    ])


def ra_hero():
    d = _rows()
    f = Figure('ra-hero', title=d['title']['text'], subtitle=d['subtitle']['text'],
               source=d['source']['text'], desc=_describe(d), logo=None)

    def node(x, y, w, h, rid, role):
        r = d[rid]
        return f.node(x, y, w, h, r['title'], r.get('detail'), role=role)

    # ---- band 1: the dev host and the NAS ------------------------------
    top = 108
    cols = [32 + PAD + i * (HOST_COL + COL_GAP) for i in range(3)]
    host_r = cols[2] + HOST_COL + PAD
    nas_x = host_r + COL_GAP
    nas_in = nas_x + PAD
    nas_w = 968 - PAD - nas_in
    r1 = top + LABEL_TOP
    r2 = r1 + NODE_H + ROW_GAP
    b1 = r2 + NODE_H + PAD
    f.group(32, top, host_r - 32, b1 - top, d['group-host']['text'])
    f.group(nas_x, top, 968 - nas_x, b1 - top, d['group-nas']['text'])

    brain = node(cols[0], r1, 2 * HOST_COL + COL_GAP, NODE_H, 'brain', 'ai')
    node(cols[2], r1, HOST_COL, NODE_H, 'services', 'neutral')
    daemon = node(cols[0], r2, HOST_COL, NODE_H, 'daemon', 'ai')
    games = node(cols[1], r2, HOST_COL, NODE_H, 'games', 'neutral')
    pxe = node(cols[2], r2, HOST_COL, NODE_H, 'pxe', 'neutral')
    node(nas_in, r1, nas_w, NODE_H, 'library', 'neutral')
    builds = node(nas_in, r2, nas_w, NODE_H, 'builds', 'neutral')

    # ---- band 2: the fleet ---------------------------------------------
    t2 = b1 + BAND_GAP
    fx = 32 + PAD
    fw = 936 - 2 * PAD
    agent_y = t2 + LABEL_TOP
    node(fx, agent_y, fw, NODE_H, 'agent', 'agent')
    pc_w = (fw - 3 * COL_GAP) // 4
    pc_y = agent_y + NODE_H + COL_GAP
    pcs = [node(fx + i * (pc_w + COL_GAP), pc_y, pc_w, NODE_H, rid, 'agent')
           for i, rid in enumerate(('pc-98', 'pc-xp', 'pc-7', 'pc-dos'))]
    b2 = pc_y + NODE_H + PAD
    f.group(32, t2, 936, b2 - t2, d['group-fleet']['text'])

    # ---- band 3: the clean-room 3dfx driver stack on .124 ----------------
    t3 = b2 + BAND_GAP
    chain_y = t3 + LABEL_TOP
    chain = [node(fx + i * (CHAIN_W + CHAIN_GAP), chain_y, CHAIN_W, CHAIN_H, rid, role)
             for i, (rid, role) in enumerate((('icd', 'icd'), ('glide', 'glide'),
                                              ('kmd', 'kernel'), ('board', 'hardware')))]
    badge_y = chain_y + CHAIN_H + COL_GAP
    x = fx
    for rid, role in (('badge-doom3', 'icd'), ('badge-ddglide', 'glide'),
                      ('badge-panel', 'neutral'), ('badge-vintage', 'vendor')):
        x = f.badge(x, badge_y, d[rid]['text'], role=role).x2 + 12
    b3 = badge_y + BADGE_H + PAD
    f.group(32, t3, 936, b3 - t3, d['group-3dfx']['text'])

    # ---- edges -------------------------------------------------------------
    gap12 = (b1 + t2) / 2
    f.edge([(daemon.cx, brain.y2), (daemon.cx, daemon.y)], arrow='both',
           label=d['edge-brain-daemon']['label'])
    f.edge([(daemon.cx, daemon.y2), (daemon.cx, agent_y)], arrow='both',
           label=d['edge-tcp']['label'], label_at=(daemon.cx, gap12))
    f.edge([(games.cx, agent_y), (games.cx, games.y2)],
           label=d['edge-lan']['label'], label_at=(games.cx, gap12))
    f.edge([(pxe.cx, pxe.y2), (pxe.cx, agent_y)],
           label=d['edge-pxe']['label'], label_at=(pxe.cx, gap12))
    f.edge([(builds.cx, b1), (builds.cx, agent_y)],
           label=d['edge-smb']['label'], label_at=(builds.cx, gap12))
    xp = pcs[1]
    ex = xp.cx                                   # from the XP box's centre, like every drop
    f.edge([(ex, xp.y2), (ex, t3)], label=d['edge-124']['label'], label_at=(ex, (b2 + t3) / 2))
    for a, b in zip(chain, chain[1:]):
        f.edge([a.right, b.left])
    return f


FIGURES = [ra_hero]
