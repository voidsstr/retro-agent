"""ra-dos: the DOS lane - how DOS games and the DOS agent reach a Windows 98 box.

One figure for the README's "The DOS lane" section: three columns, each a route
read top to bottom.

* The catalog, over HTTP: survey_share.py reads every share zip's central
  directory, gen_catalog.py turns the survey into GAMES.CAT and gen_tiles.py
  renders preview tiles; retro-dosgames-http serves all three on :8181, because
  DOS cannot read the share's long names; DOSGAME.EXE searches the ~3,000-title
  catalog as you type and installs with HTGET, UNZIP and the title's installer.
* The agent stages them: on Windows 9x only, the agent's dosstage.c copies
  doschat\\ and dosgame\\ from the share into C:\\DOSCHAT and C:\\DOSGAME (tiles
  opt-in, skipped below 6 MB of free RAM); DOSCHAT.EXE is the agent and the chat
  in one real-mode exe on the same protocol.
* Real DOS: stage_win9x_dos.py stages each title from its spec; a title that
  runs only in real MS-DOS gets a launcher that copies it to C:\\GAMES, arms a
  one-shot rundos line in AUTOEXEC.BAT and restarts, so the game runs before
  Windows loads.

Every label cites the facts it rests on: data/ra-dos.json, each fact a file, a
line and a verbatim quote in this repository. The build checks every quote,
refuses a label showing a number that is not a number of its cited quotes, and
refuses a fact that no label cites.

    python3 docs/readme/src/build.py --only ra_dos
    python3 docs/readme/src/render.py ra-dos
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import TYPE, Figure

DATA = 'ra-dos'

# Three lane groups across the 936-wide content area: 300 + 16 + 300 + 16 + 304.
LANE_X, LANE_W = (32, 348, 664), (300, 300, 304)
GROUP_TOP_PAD, GROUP_PAD = 40, 16
ROW_GAP = 32

_NUM = re.compile(r'\d+')


class Facts:
    """The rows of data/ra-dos.json: checked, cited, all drawn."""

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


def ra_dos():
    c = Facts()
    f = Figure(
        'ra-dos',
        title='The DOS lane',
        subtitle=c('A catalog over HTTP, two DOS programs the agent stages, and real DOS '
                   'when Windows cannot', 'http', 'stage_what', 'rd_why'),
        source='Sources: scripts/dosgames/README.md and stage_win9x_dos.py, '
               'agent/doschat/README.md and CLAUDE.md; a file, line and quote per label in '
               'docs/readme/src/data/ra-dos.json.', logo=None)
    leg = f.legend([('neutral', 'On the dev host, or files'), ('agent', 'Agent and fleet programs'),
                    ('hardware', 'The box itself')], y=108, kind='node')

    lanes = [
        (c('The catalog, over HTTP', 'http'), [
            (c('gen_catalog.py', 'catalog'),
             c(['survey_share.py reads every', "share zip's index (3,795",
                'archives) for GAMES.CAT;', 'gen_tiles.py draws previews'],
               'survey', 'survey_n', 'catalog', 'tiles'), 'neutral'),
            (c('retro-dosgames-http', 'http'),
             c(['serves the catalog, the zips', 'and the tiles on :8181: DOS',
                "cannot read the share's long", 'names'], 'http', 'longnames'), 'neutral'),
            (c('DOSGAME.EXE', 'dosgame_what'),
             c(['searches ~3,000 titles as you', 'type; installs with HTGET,',
                "UNZIP and the title's installer;", 'VGA mode-13h previews'],
               'dosgame_what', 'dosgame_install', 'dosgame_13h'), 'agent'),
        ]),
        (c('The agent stages them', 'stage_what'), [
            (c('doschat\\ and dosgame\\', 'stage_what'),
             c(['the two DOS programs, on the', 'share beside the agent'],
               'stage_what'), 'neutral'),
            (c('dosstage.c, in the agent', 'stage_file'),
             c(['on Windows 9x only, copies', 'them to C:\\DOSCHAT and',
                'C:\\DOSGAME; tiles opt-in;', 'none below 6 MB free RAM'],
               'stage_9xme', 'stage_9x', 'stage_where', 'stage_tiles', 'stage_6mb'), 'agent'),
            (c('DOSCHAT.EXE', 'doschat_size'),
             c(['the agent and the chat in one', '~88 KB real-mode exe on TCP',
                '9898 and UDP 9899; claimed', 'like any box'],
               'doschat_size', 'doschat_proto', 'doschat_udp', 'doschat_claim'), 'agent'),
        ]),
        (c('Real DOS', 'rd_why'), [
            (c('stage_win9x_dos.py', 'rd_spec'),
             c(['stages each Win9x DOS title', 'from its spec; one that runs',
                'only in real MS-DOS gets a', 'launcher'], 'rd_spec', 'rd_why'),
             'neutral'),
            (c("The title's launcher", 'rd_copy'),
             c(['copies the game to C:\\GAMES,', 'arms a one-shot rundos line in',
                'AUTOEXEC.BAT and restarts', 'with FORCE'], 'rd_copy', 'rd_force'), 'neutral'),
            (c('Real MS-DOS', 'rd_before'),
             c(['the game runs before Windows', 'loads; Windows starts again',
                'when it quits; an EMS title', "boots the menu's EMS entry"],
               'rd_before', 'rd_again', 'rd_ems'), 'hardware'),
        ]),
    ]
    # each row is as tall as its tallest node, and every node in it is padded to the same
    # number of lines, so the three columns line up title for title
    n_rows = len(lanes[0][1])
    lines = [max(len(nodes[i][1]) for _, nodes in lanes) for i in range(n_rows)]
    heights = [need_h([''] * n) for n in lines]
    top = _ceil4(leg.y2 + 24)
    ys = [top + GROUP_TOP_PAD]
    for h in heights[:-1]:
        ys.append(ys[-1] + h + ROW_GAP)
    group_h = ys[-1] + heights[-1] + GROUP_PAD - top
    drawn = []
    for (label, nodes), gx, gw in zip(lanes, LANE_X, LANE_W):
        f.group(gx, top, gw, group_h, label)
        col = [f.node(gx + 16, y, gw - 32, h, t, list(d) + [''] * (n - len(d)), role=role)
               for (t, d, role), y, h, n in zip(nodes, ys, heights, lines)]
        for a, b in zip(col, col[1:]):
            f.edge([a.bottom, b.top])
        drawn.append(col)

    # the agent's copy of DOSGAME lands in lane 1's DOSGAME.EXE
    stage, dosgame = drawn[1][1], drawn[0][2]
    gap = (stage.y2 + dosgame.y) / 2
    f.edge([(stage.x + 0.25 * stage.w, stage.y2), (stage.x + 0.25 * stage.w, gap),
            (dosgame.x + 0.85 * dosgame.w, gap), (dosgame.x + 0.85 * dosgame.w, dosgame.y)],
           dashed=True)

    f.note(c('The catalog, over HTTP: survey_share.py reads every share zip\u2019s central '
             'directory (3,795 archives) and gen_catalog.py turns the survey into GAMES.CAT, '
             'while gen_tiles.py renders 320x200x256 preview tiles in DOSBox-X; '
             'retro-dosgames-http serves the catalog, the zips and the tiles on port 8181, '
             'because DOS cannot read the share\u2019s long names; and DOSGAME.EXE searches the '
             '~3,000-title catalog as you type and installs a game with HTGET, UNZIP and the '
             'title\u2019s own installer, with VGA mode-13h previews.',
             'survey', 'survey_n', 'catalog', 'tiles', 'http', 'longnames', 'dosgame_what',
             'dosgame_install', 'dosgame_13h'))
    f.note(c('The agent stages them: on Windows 9x only, the agent\u2019s dosstage.c copies '
             'doschat and dosgame from the share into C:\\DOSCHAT and C:\\DOSGAME at start, the '
             'preview tiles only when opted in, and nothing below 6 MB of free RAM; a dashed '
             'line marks its copy of DOSGAME. DOSCHAT.EXE is the agent and the chat in one '
             '~88 KB real-mode exe on TCP 9898 and UDP 9899, claimed by the chat daemon like any '
             'other box.',
             'stage_what', 'stage_9xme', 'stage_9x', 'stage_where', 'stage_tiles', 'stage_6mb', 'stage_file',
             'doschat_size', 'doschat_proto', 'doschat_udp', 'doschat_claim'))
    f.note(c('Real DOS: stage_win9x_dos.py stages each Win9x DOS title from its spec, and a '
             'title that runs only in real MS-DOS gets a launcher that copies the game to '
             'C:\\GAMES, arms a one-shot rundos line in AUTOEXEC.BAT and restarts with FORCE; '
             'the game runs before Windows loads, Windows starts again when it quits, and an EMS '
             'title picks the boot menu\u2019s EMS entry for that boot.',
             'rd_spec', 'rd_why', 'rd_copy', 'rd_force', 'rd_before', 'rd_again', 'rd_ems'))
    c.check_all_cited()
    return f


FIGURES = [ra_dos]
# No charts, so no table twins.
