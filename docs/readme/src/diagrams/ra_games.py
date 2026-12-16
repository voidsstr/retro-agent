"""ra-games: the staged-game pipeline, from one install to every box that can run it.

    python3 docs/readme/src/build.py --only ra_games
    python3 docs/readme/src/render.py ra-games

The figure reads top to bottom in three bands, each named by how often it runs:

* ONCE PER TITLE - the game is installed in a build VM (the XP QEMU guest or the
  Windows 98 SE 86Box machine), its installed tree is captured and published
  whole to Games-Library\\<Title>\\ by stage-new-title.py, and
  validate-staged-library.py checks the library;
* ONCE PER HARDWARE PROFILE - the dev host's capability-gate planner: the
  deterministic rules decide hard NO and RUN by arithmetic, only the MARGINAL
  band goes to the language model, and one verdict file per profile_hash is
  published to the library;
* EVERY BOX, EVERY SYNC - retro-autodeploy starts GAMESYNC on every box; the gate
  (the host's verdict wins, else the same rules locally), the copy, install.reg,
  GAMERES (this monitor's mode and refresh) and the desktop icons.

EVERY FACT IS IN data/ra-games.json with the file, line and verbatim quote it
came from (files in this repository). The figure refuses to build when a row
has no provenance, when its quote is no longer in its file, when a row's value
is not inside its own quote, when a node cites an id the data does not have, or
when a row is cited by nothing (the data is exactly what the figure says). A
quote that is still in its file but has MOVED more than three lines from the
recorded line does not stop the build - CLAUDE.md is edited daily - but it is
reported on stderr with the line it is on now, so the data can be refreshed.
"""

import math
import os
import sys

from svgkit import TYPE, Figure, text_width
from build import DataError, provenance, rows_of, verify_quote, REPO

DATA = 'ra-games'

# Layout. Two columns of the 936-wide content area and a corridor between them
# for the three elbow edges (validator -> library, HWPROFILE -> rules, verdict
# file -> gate), each on its own x so no two of them cross. The two dashed elbows
# join their targets in the upper and lower quarters, so their hooks do not
# interlock into one staircase. The colour key sits top-left, as in every figure.
LEFT_X, LEFT_W = 32, 496            # left column groups (x 32..528)
RIGHT_X, RIGHT_W = 560, 408         # right column group (x 560..968)
LN_X, LN_W = 48, 464                # left-column nodes (inside their groups)
RN_X, RN_W = 576, 376               # right-column nodes
CORRIDOR_X = 544                    # the validator's elbow edge into the library
PROFILE_X = 536                     # HWPROFILE up to the host's rules
VERDICT_X = 552                     # the published verdicts down to the gate
SPINE_X = LN_X + LN_W // 2          # 280: library -> autodeploy -> gate
H1, H2, H3 = 56, 72, 88             # node heights for one, two and three detail lines


def _badge_w(s):
    """The width f.badge() gives a role badge holding `s` (svgkit's own rule)."""
    size, weight = TYPE['badge']
    return math.ceil(text_width(s, size, weight) + 2 * 11 + 14)


def _norm(s):
    return ' '.join(str(s).split())


def _quote_line_now(row):
    """The line the row's quote starts on today, or None when it is gone."""
    f, _, quote = provenance(row)
    path = os.path.join(REPO, f)
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.read().split('\n')
    q = _norm(quote)
    for i in range(len(lines)):
        if q in _norm(' '.join(lines[i:i + 12])) and \
                q not in _norm(' '.join(lines[i + 1:i + 12])):
            return i + 1
    return None


class Facts:
    """The figure's data rows by id; cite() marks the ones the figure draws."""

    def __init__(self):
        rows = rows_of(DATA)            # every row has a file, a line and a quote
        self.rows, self.used = {}, set()
        for r in rows:
            rid = r.get('id')
            if not rid or rid in self.rows:
                raise DataError('%s: row id %r is missing or repeated' % (DATA, rid))
            f, line, quote = provenance(r)
            if 'value' in r and str(r['value']) not in str(quote):
                raise DataError('%s: row %r draws %r, which is not in its own quote'
                                % (DATA, rid, r['value']))
            if not verify_quote(r):
                now = _quote_line_now(r)
                if now is None:
                    raise DataError('%s: row %r - the quote is no longer in %s, so the '
                                    'figure no longer has a source for it: %r'
                                    % (DATA, rid, f, quote))
                print('warning: %s row %r: the quote moved from %s:%d to line %d - '
                      'refresh data/%s.json' % (DATA, rid, f, line, now, DATA),
                      file=sys.stderr)
            self.rows[rid] = r

    def cite(self, *ids):
        for rid in ids:
            if rid not in self.rows:
                raise DataError('%s: the figure cites %r, which data/%s.json does not have'
                                % (DATA, rid, DATA))
            self.used.add(rid)

    def value(self, rid):
        """A drawn number or name, taken from the row so it cannot drift from it."""
        self.cite(rid)
        row = self.rows[rid]
        if 'value' not in row:
            raise DataError('%s: row %r has no value to draw' % (DATA, rid))
        return str(row['value'])

    def source_line(self):
        """The footer, made from the data: every cited file, or its folder when
        several files in one folder are cited - so it cannot fall behind the rows."""
        by_dir = {}
        for f in sorted({provenance(r)[0] for r in self.rows.values()}):
            by_dir.setdefault(os.path.dirname(f), []).append(f)
        parts = [fs[0] if (not d or len(fs) == 1) else d + '/'
                 for d, fs in sorted(by_dir.items())]
        return ('Sources (file, line and quote per fact: docs/readme/src/data/%s.json): %s.'
                % (DATA, ', '.join(parts)))

    def check_all_used(self):
        idle = sorted(set(self.rows) - self.used)
        if idle:
            raise DataError('%s: rows %s are cited by nothing the figure draws - drop '
                            'them or draw them' % (DATA, ', '.join(idle)))


def ra_games():
    fx = Facts()
    V = fx.value

    f = Figure(
        'ra-games',
        title='Staged games: one install, every box that can run it',
        subtitle="Captured once from a build VM, then gated, copied and set to "
                 "each box's own monitor",
        source=fx.source_line(),
        desc='The staged-game pipeline in three bands. Once per title, never on a fleet '
             'box: a game is installed in a build VM - Windows XP under QEMU or Windows '
             '98 SE under 86Box - and its installed tree is captured and staged whole on '
             'the NAS as Games-Library\\<Title>\\ with launch.txt, install.reg, its own '
             'icon, requires.json, fullscreen set in the tree and the FLEETRES launcher; '
             'validate-staged-library.py checks that the library would deploy cleanly to '
             'a brand-new box. retro-autodeploy sees a new title or deploy generation and '
             'starts GAMESYNC on every box that answers. Once per hardware profile, on '
             'the dev host: the host reads each box\'s HWPROFILE; deterministic rules '
             '(the same code the agent runs) decide hard NO and RUN by arithmetic; only '
             'the MARGINAL band - within %s of a title\'s minimum, or a GPU one level '
             'short - goes to ollama running %s; one verdict file per '
             'profile_hash is published to the library. On every box at every sync: '
             'HWPROFILE gives the profile_hash; the capability gate takes the host\'s '
             'verdict, else the agent\'s own rules, and only a NO blocks a title; the '
             'copy skips a file only when size and write time match and never deletes, '
             'then merges install.reg; GAMERES sets this monitor\'s mode from EDID and '
             'the driver\'s mode list at its best refresh, after install.reg and at '
             'every agent start; and a desktop icon is made for every launch.txt line, '
             'auto-arranged and read back. Every sync reports titles_gated, '
             'titles_skipped, failed_files, files_written and gameres_verify_wrong.'
             % (V('band-marginal'), V('llm-model')), logo=None)

    leg = f.legend([('agent', 'Retro agent and fleet tools'),
                    ('ai', 'Language model: the MARGINAL band only'),
                    ('neutral', 'Windows, games and files'),
                    ('hardware', 'Hardware')], y=108, kind='node')

    # ---- band A: once per title ------------------------------------------------
    a_top = leg.y2 + 24
    fx.cite('vm-rule', 'vm-why', 'vm-permanent')
    vm_y, vm_w = a_top + 40, 220
    fx.cite('vm-xp-agent', 'vm-98-agent')
    xp = f.node(LN_X, vm_y, vm_w, H2, 'XP build VM',
                ['%s · %s' % (V('vm-xp-qemu'), V('vm-xp-disk')), 'the retro agent inside'],
                role='neutral')
    w98 = f.node(LN_X + LN_W - vm_w, vm_y, vm_w, H2, 'Win98 SE build VM',
                 ['%s · %s' % (V('vm-98'), V('vm-98-shape')), 'Voodoo 2 · agent inside'],
                 role='neutral')
    lib_y = vm_y + H2 + 44
    fx.cite('library-nas', 'title-tree', 'title-launch', 'title-reg', 'title-icon',
            'title-requires', 'title-fullscreen', 'title-fleetres')
    lib = f.node(LN_X, lib_y, LN_W, H3, 'Games-Library\\<Title>\\',
                 ['the installed tree on the NAS, as setup left it',
                  '+ launch.txt · install.reg · its own icon',
                  '+ requires.json · fullscreen in the tree · FLEETRES'],
                 role='neutral')
    fx.cite('stage-whole', 'stage-rename')
    gap_mid = (xp.y2 + lib.y) / 2
    f.edge([xp.bottom, (xp.cx, lib.y)])
    f.edge([w98.bottom, (w98.cx, lib.y)])
    f.pill((xp.cx + w98.cx) / 2, gap_mid, 'captured, then staged whole')
    f.group(LEFT_X, a_top, LEFT_W, lib.y2 + 16 - a_top, 'Once per title · never on a fleet box')

    # The validator checks the library (dev host), dashed into the library node.
    fx.cite('validator-question', 'validator-exit')
    val = f.node(RN_X, vm_y, RN_W, H2, 'validate-staged-library.py',
                 ['would the library deploy cleanly to a',
                  'brand-new box? exit %s only when all pass' % V('validator-exit')],
                 role='agent')
    lib_in = lib.port('right', 0.25)
    f.edge([val.left, (CORRIDOR_X, val.cy), (CORRIDOR_X, lib_in.y), lib_in], dashed=True)

    # ---- retro-autodeploy: the hand-off from the library to every box -----------
    fx.cite('autodeploy-what', 'autodeploy-titles', 'autodeploy-gen', 'autodeploy-cmd',
            'autodeploy-boxes', 'autodeploy-idle')
    ad = f.node(LN_X, lib.y2 + 16 + 24, LN_W, H2, 'retro-autodeploy',
                ['a new title or deploy generation on the NAS:',
                 'GAMESYNC RESET + START on every box that answers'],
                 role='agent')
    f.edge([(SPINE_X, lib.y2), (SPINE_X, ad.y)])

    # ---- band B: once per hardware profile (the gate's planner) ----------------
    b_top = val.y2 + 28
    fx.cite('cache-profile', 'dev-host', 'planner-host', 'rules-mirror', 'band-no',
            'band-arith', 'band-run')
    rules = f.node(RN_X, b_top + 40, RN_W, H2, 'Deterministic rules',
                   ["the agent's own gamegate.h, mirror-tested",
                    'hard NO and RUN: arithmetic, no model call'],
                   role='agent')
    fx.cite('llm-only', 'band-marginal-llm')
    llm_w = 280
    llm = f.node(RN_X, rules.y2 + 32, llm_w, H2,
                 'ollama · %s' % V('llm-model'),
                 ["within %s of a title's minimum," % V('band-marginal'),
                  'or a GPU exactly one level short'],
                 role='ai')
    fx.cite('publish', 'publish-per-profile')
    verdicts = f.node(RN_X, llm.y2 + 32, RN_W, H1, '_gamegate\\<profile_hash>.txt',
                      ['one file per hardware profile, on the NAS'], role='neutral')
    f.edge([(llm.cx, rules.y2), (llm.cx, llm.y)], label='MARGINAL only')
    f.edge([(llm.cx, llm.y2), (llm.cx, verdicts.y)])
    bypass_x = RN_X + RN_W - 40
    f.edge([(bypass_x, rules.y2), (bypass_x, verdicts.y)], label='NO and RUN')
    f.group(RIGHT_X, b_top, RIGHT_W, verdicts.y2 + 16 - b_top,
            'Once per hardware profile · dev host')

    # ---- band C: every box, every sync -------------------------------------------
    c_top = ad.y2 + 24
    fx.cite('hwprofile', 'profile-agent')
    hwp = f.node(LN_X, c_top + 40, LN_W, H2, 'HWPROFILE',
                 ['CPU, clock, RAM, active GPU, OS, DirectX',
                  '→ a reboot-stable profile_hash'],
                 role='agent')
    fx.cite('host-wins', 'only-no', 'fail-open', 'gated-logged')
    gate = f.node(LN_X, hwp.y2 + 24, LN_W, H2, 'Capability gate',
                  ["the host's verdict wins, else the agent's own rules",
                   'only a NO blocks a title; absent data never does'],
                  role='agent')
    fx.cite('copy-resume', 'never-deletes', 'merge-reg')
    copy = f.node(LN_X, gate.y2 + 24, LN_W, H2, 'Copy what passes and fits',
                  ['skips a file only when its size and write time match',
                   "never deletes; then merges the title's install.reg"],
                  role='agent')
    fx.cite('gameres-what', 'gameres-probe', 'gameres-refresh', 'gameres-after',
            'gameres-every-start')
    res = f.node(LN_X, copy.y2 + 24, LN_W, H2, "GAMERES: this monitor's mode",
                 ["EDID and the driver's own mode list; the best refresh",
                  'after install.reg, and again at every agent start'],
                 role='agent')
    fx.cite('shortcut-per-line', 'icon-explicit', 'auto-arrange', 'arrange-readback',
            'icons-unchanged')
    desk = f.node(LN_X, res.y2 + 24, LN_W, H2, 'An icon for every launch.txt line',
                  ['Auto Arrange set, then the bit read back',
                   'rebuilt only when the desktop changed'],
                  role='agent')
    f.group(LEFT_X, c_top, LEFT_W, desk.y2 + 16 - c_top, 'Every box · every sync')
    f.edge([(SPINE_X, ad.y2), (SPINE_X, hwp.y)])
    f.connect(hwp, gate)
    f.connect(gate, copy)
    f.connect(copy, res)
    f.connect(res, desk)
    # The host reads each box's HWPROFILE (dashed: a read, not the sync's own
    # flow) and the published verdicts come back down to the gate. Each takes its
    # own x in the corridor between the columns, so neither crosses the other.
    fx.cite('profile-host')
    rules_in = rules.port('left', 0.75)
    f.edge([hwp.right, (PROFILE_X, hwp.cy), (PROFILE_X, rules_in.y), rules_in], dashed=True)
    f.edge([verdicts.left, (VERDICT_X, verdicts.cy), (VERDICT_X, gate.cy), gate.right])

    # The box's own monitor feeds GAMERES.
    fx.cite('monitor-edid', 'monitor-vrange', 'monitor-modes')
    mon = f.node(RN_X, res.y, RN_W, H2, "This box's monitor",
                 ['EDID: native mode, LCD or CRT,', 'and the vertical-refresh range'],
                 role='hardware')
    f.edge([mon.left, res.right])

    # What every sync reports: the counters GAMESYNC STATUS carries, each with
    # what it means. A badge holds the counter's own name from the source.
    p_top = verdicts.y2 + 16 + 24
    reports = [
        ('status-gated', 'meaning-gated', 'the box cannot run it'),
        ('status-skipped', 'meaning-skipped', 'no room on the disk'),
        ('status-failed', 'meaning-failed', '0, else not marked done'),
        ('status-written', 'meaning-written', '0 on a settled box'),
        ('status-verify', 'meaning-verify', '0 on a settled box'),
    ]
    names = [V(key) for key, _, _ in reports]
    col = RN_X + max(_badge_w(n) for n in names) + 16
    for i, ((_, meaning, text), name) in enumerate(zip(reports, names)):
        fx.cite(meaning)
        y = p_top + 40 + 28 * i
        f.badge(RN_X, y, name, role='agent')
        f.text(col, y + 12, text, size=13.5, ink='secondary', v='middle',
               max_width=RN_X + RN_W - col)
    p_bot = p_top + 40 + 28 * len(reports) - 4 + 16
    if p_bot + 24 > mon.y:
        raise ValueError('the report panel (to y=%d) runs into the monitor node (y=%d)'
                         % (p_bot, mon.y))
    f.group(RIGHT_X, p_top, RIGHT_W, p_bot - p_top, 'What every sync reports')

    fx.check_all_used()
    return f


FIGURES = [ra_games]
# No charts, so no table twins: build.py registers none for this figure.
