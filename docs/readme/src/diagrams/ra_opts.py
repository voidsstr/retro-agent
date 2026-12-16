"""ra-opts: optimising the clean-room stack, July to December 2026.

A timeline in five eras, top to bottom - the card and box each era measured
on, and the stack it ran - with, in each era:

  cards   the changes we KEPT, each in the colour of the layer it lives in
          (our OpenGL ICD, our Glide and its settings, our kernel driver
          vcr-kmd), with what it measured in an A/B on that box: a gain, a
          cost paid for correctness, or what it made possible
  tags    the changes we ALSO TRIED: no gain, a loss, or not adopted - the
          negative results stay in the record, and in the figure

Every gain is a same-box A/B; nothing here compares one box with another.

Every string the figure shows is a row of data/ra-opts.json with the file,
line and verbatim quote it comes from. The figure refuses to build when a
quote is no longer at its line (build.verify_quote), and when it would show a
number that none of its row's quotes contains - except a percentage the
sources do not print, which the row derives from its two quoted values and
this module recomputes.
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import (Figure, LayoutError, SPARE, TYPE, md_table, require_fit, text_width)

ERAS = ('jul', 'aug', 'sep24', 'sep26', 'q4')
LAYERS = ('icd', 'glide', 'kernel')

GROUP_X, GROUP_W = 32, 936
PAD = 16                      # group border to its cards and tags
COL_GAP = 16
CARD_W = (GROUP_W - 2 * PAD - COL_GAP) // 2      # 444: two cards a row
CARD_H = 52                   # a title and one detail line
CARD_GAP = 8
CARD_TOP = 40                 # group top to its first card (the label sits at +24)
TAG_H = 24                    # svgkit badge height
TAG_GAP = 8
TAGS_TOP = 12                 # last card to the tag row
GROUP_BOTTOM = 16
GROUP_GAP = 16
OUTCOME = (17, 700)           # the measured effect, right-aligned on the title line
OUTCOME_GAP = 12              # title end to outcome start, at the least


# --------------------------------------------------------------------------
# Data: provenance, and every number shown must be in the quotes
# --------------------------------------------------------------------------

_NUM = re.compile(r'(?<![\w.])\d+(?:\.\d+)*')


def _numbers(s):
    """The numbers a reader sees in `s` (versions as one token, 640x480 as two).

    A digit glued to letters is a name, not a number (H1, DOT3, pentium4, r10);
    the words 3dfx and 3DNow! are names too. A colour depth written x32 counts
    as 32, so 1024x768x32 on a card matches a source's "x32" column.
    """
    s = s.replace('×', 'x')
    s = re.sub(r'(?i)3dfx|3dnow!?', ' ', s)
    s = re.sub(r'(?<=\d)x(?=\d)', ' ', s)            # 640x480 -> 640 480
    s = re.sub(r'(?<![A-Za-z])x(?=\d)', ' ', s)      # x32 -> 32
    return set(_NUM.findall(s))


def _quotes(row):
    return [row] + list(row.get('also') or [])


def _shown(row):
    keys = ('label', 'context') if row['kind'] == 'era' else \
        ('title', 'detail', 'outcome') if row['kind'] == 'card' else ('text',)
    return [row[k] for k in keys if row.get(k)]


def _pct(before, after, shown):
    """The derived percentage, formatted with as many decimals as `shown` has."""
    m = re.fullmatch(r'([+−])(\d+(?:\.(\d+))?)%', shown)
    if not m:
        raise DataError('ra-opts: derived outcome %r is not a signed percentage' % shown)
    d = len(m.group(3) or '')
    v = (after / before - 1) * 100
    return '%s%.*f%%' % ('+' if v >= 0 else '−', d, abs(v))


def _facts():
    rows = rows_of('ra-opts')
    stale, missing = [], []
    for r in rows:
        for q in _quotes(r):
            if not verify_quote(q):
                stale.append('%s (%s:%s)' % (r['id'], q['file'], q['line']))
        quoted = set()
        for q in _quotes(r):
            quoted |= _numbers(q['quote'])
        shown = set()
        for s in _shown(r):
            shown |= _numbers(s)
        der = r.get('derived')
        if der:
            want = _pct(der['before'], der['after'], der['outcome'])
            if r.get('outcome') != der['outcome'] or want != der['outcome']:
                raise DataError('ra-opts: %s shows %r, but %s -> %s is %s'
                                % (r['id'], r.get('outcome'), der['before'], der['after'], want))
            shown -= _numbers(der['outcome'])
            for v in (der['before'], der['after']):
                if ('%g' % v) not in quoted and str(v) not in quoted:
                    missing.append('%s: derived input %s' % (r['id'], v))
        for n in sorted(shown - quoted):
            missing.append('%s: %s' % (r['id'], n))
    if stale:
        raise DataError('ra-opts: these quotes are no longer at their lines - re-read the source '
                        'and update data/ra-opts.json: %s' % ', '.join(stale))
    if missing:
        raise DataError('ra-opts: the figure would show numbers no quote of their row contains: %s'
                        % '; '.join(missing))
    return rows


# --------------------------------------------------------------------------
# Layout helpers
# --------------------------------------------------------------------------

def _tag_w(s):
    """svgkit.badge's width for a label with a dot (12.5 px text, 11 + 11 padding, 14 dot)."""
    size, weight = TYPE['badge']
    return math.ceil(text_width(s, size, weight) + 2 * 11 + 14)


def _title_baseline(y):
    """The title baseline svgkit.node uses for a title and ONE detail line, centred."""
    tsize, dsize = TYPE['node_title'][0], TYPE['node_detail'][0]
    block_top, block_bot = -0.72 * tsize, 20 + 0.22 * dsize
    return y + CARD_H / 2 - (block_bot + block_top) / 2


def _flow(widths, x0, x1):
    """Rows of (index, x) for items of `widths` flowed left to right in [x0, x1].

    Filled greedily, then balanced like svgkit's legend - the rows filled to
    the narrowest width that needs no more rows than the full one - when that
    leaves no row as short as the greedy fill's shortest: a lone tag moves up
    beside the others, and a balanced fill that would strand one at the top
    instead is not taken.
    """
    def fill(limit):
        rows, x = [[]], x0
        for i, w in enumerate(widths):
            if rows[-1] and x + w > x0 + limit:
                rows.append([])
                x = x0
            rows[-1].append((i, x))
            x += w + TAG_GAP
        return rows
    if max(widths) > x1 - x0:
        raise LayoutError('ra-opts: a tag %d wide does not fit a row of %d'
                          % (max(widths), x1 - x0))
    rows = fill(x1 - x0)
    if len(rows) > 1:
        lo, hi = max(widths), x1 - x0
        while hi - lo > 1:
            mid = (lo + hi) / 2
            if len(fill(mid)) <= len(rows):
                hi = mid
            else:
                lo = mid
        balanced = fill(hi)
        if min(map(len, balanced)) > min(map(len, rows)):
            rows = balanced
    return rows


def _speak(s):
    """Text for the screen-reader description: arrows and dots read as words."""
    return s.replace(' → ', ' to ').replace(' · ', ', ').replace('−', 'minus ')


# --------------------------------------------------------------------------
# The figure
# --------------------------------------------------------------------------

def ra_opts():
    rows = _facts()
    eras = {r['id']: r for r in rows if r['kind'] == 'era'}
    if tuple(eras) != ERAS:
        raise DataError('ra-opts: the eras are %s, expected %s' % (list(eras), list(ERAS)))
    for r in rows:
        if r['kind'] != 'era' and (r.get('era') not in eras or r.get('layer') not in LAYERS):
            raise DataError('ra-opts: row %s has era %r and layer %r'
                            % (r['id'], r.get('era'), r.get('layer')))

    f = Figure('ra-opts',
               title='Optimising the clean-room stack',
               subtitle='Every measured step, July to December 2026: what we kept, and what '
                        'else we tried',
               source='Sources: voodoo-cleanroom/CHANGELOG.md, voodoo-cleanroom/README.md '
                      '§15, vcr-kmd/README.md and evidence/, docs/v56k-benchmark-plan.md '
                      '- every entry with its line and quote in '
                      'docs/readme/src/data/ra-opts.json.',
               desc='The optimisation timeline of the clean-room driver stack, July to '
                    'December 2026, in five eras. Each era names the card, box and stack it '
                    'measured on; cards are the changes we kept, each with what it measured '
                    'in an A/B on that box, and tags are the changes we also tried that gave '
                    'no gain, a loss, or were not adopted.')

    # ---- legend: the layer colours, and what a card and a tag mean ---------
    leg = f.legend([('icd', 'Our OpenGL ICD'), ('glide', 'Our Glide, and its settings'),
                    ('kernel', 'Our kernel driver, vcr-kmd')], y=108, kind='node')
    key = 'Card: kept, with what it measured · tag: also tried'
    ksize = TYPE['legend'][0]
    if leg.x2 + 24 + text_width(key, ksize) * (1 + SPARE) > f.right:
        raise LayoutError('ra-opts: the legend key %r does not fit beside the legend' % key)
    f.text(f.right, leg.cy, key, size=ksize, ink='muted', anchor='end', v='middle')

    # ---- the eras ------------------------------------------------------------
    gsize, gweight = TYPE['group_label']
    csize = 12.5
    y = leg.y2 + 20
    inner_x0, inner_x1 = GROUP_X + PAD, GROUP_X + GROUP_W - PAD
    for era_id in ERAS:
        era = eras[era_id]
        cards = [r for r in rows if r['kind'] == 'card' and r['era'] == era_id]
        tags = [r for r in rows if r['kind'] == 'tag' and r['era'] == era_id]
        if not cards:
            raise DataError('ra-opts: era %s has no kept change' % era_id)
        n_card_rows = math.ceil(len(cards) / 2)
        cards_h = n_card_rows * CARD_H + (n_card_rows - 1) * CARD_GAP

        also = 'Also tried'
        also_w = text_width(also.upper(), gsize, gweight, 'sans', 1.2)
        tags_x0 = inner_x0 + math.ceil(also_w) + 16
        tag_rows = _flow([_tag_w(t['text']) for t in tags], tags_x0, inner_x1) if tags else []
        tags_h = len(tag_rows) * TAG_H + (len(tag_rows) - 1) * TAG_GAP if tags else 0

        h = CARD_TOP + cards_h + (TAGS_TOP + tags_h if tags else 0) + GROUP_BOTTOM
        g = f.group(GROUP_X, y, GROUP_W, h, era['label'])
        # the era's context - box, CPU, stack - on the label's line, right-aligned
        lw = text_width(era['label'].upper(), gsize, gweight, 'sans', 1.2)
        room = GROUP_W - 2 * PAD - lw - 24
        require_fit('ra-opts', 'era context', era['context'], room, csize)
        f.text(g.x2 - PAD, y + 24, era['context'], size=csize, ink='muted', anchor='end')

        cy = y + CARD_TOP
        for i, c in enumerate(cards):
            cx = inner_x0 + (i % 2) * (CARD_W + COL_GAP)
            ry = cy + (i // 2) * (CARD_H + CARD_GAP)
            # the outcome shares the title's line: title, gap and outcome must fit together
            tsize, tweight = TYPE['node_title']
            need = (text_width(c['title'], tsize, tweight) * (1 + SPARE) + OUTCOME_GAP +
                    text_width(c['outcome'], *OUTCOME))
            avail = CARD_W - 20 - 16
            if need > avail:
                raise LayoutError('ra-opts: card %r and its outcome %r need %d of %d units'
                                  % (c['title'], c['outcome'], math.ceil(need), avail))
            node = f.node(cx, ry, CARD_W, CARD_H, c['title'], c['detail'], role=c['layer'])
            f.text(node.x2 - 16, round(_title_baseline(ry), 2), c['outcome'], size=OUTCOME[0],
                   weight=OUTCOME[1], ink='primary', anchor='end', collide=False)

        if tags:
            ty = cy + cards_h + TAGS_TOP
            f.text(inner_x0, ty + TAG_H / 2, also, size=gsize, weight=gweight, ink='group',
                   upper=True, letter_spacing=1.2, v='middle')
            for r_i, row in enumerate(tag_rows):
                for i, x in row:
                    f.badge(x, ty + r_i * (TAG_H + TAG_GAP), tags[i]['text'],
                            role=tags[i]['layer'])

        f.note('%s (%s). Kept: %s.%s' % (
            _speak(era['label']), _speak(era['context']),
            '; '.join('%s - %s - %s' % (c['title'], _speak(c['detail']), _speak(c['outcome']))
                      for c in cards),
            (' Also tried: %s.' % '; '.join(_speak(t['text']) for t in tags)) if tags else ''))
        y = y + h + GROUP_GAP
    return f


LAYER_NAME = {'icd': 'OpenGL ICD', 'glide': 'Glide', 'kernel': 'vcr-kmd'}


def _source(row):
    """'[file](file), line N': a markdown file has no line anchors on GitHub."""
    f, line = row['file'], row['line']
    if f.lower().endswith('.md'):
        return '[`%s`](%s), line %d' % (f, f, line)
    return '[`%s`, line %d](%s#L%d)' % (f, line, f, line)


def ra_opts_table():
    """The figure as text, era by era: every kept change and every other change tried,
    with what it measured and the file and line it comes from (the same rows,
    checked the same way)."""
    rows = _facts()
    out = []
    for era in (r for r in rows if r['kind'] == 'era'):
        body = []
        for r in rows:
            if r.get('era') != era['id'] or r['kind'] == 'era':
                continue
            if r['kind'] == 'card':
                body.append(['Kept', LAYER_NAME[r['layer']], r['title'], r['detail'],
                             r['outcome'], _source(r)])
            else:
                change, _, result = r['text'].partition(': ')
                body.append(['Also tried', LAYER_NAME[r['layer']], change, '', result,
                             _source(r)])
        out.append('**%s** · %s\n\n%s' % (era['label'], era['context'],
                                         md_table(['', 'Layer', 'Change', 'What it measured',
                                                   'Result', 'Source'], body)))
    return '\n\n'.join(out)


FIGURES = [ra_opts]
MARKDOWN = {'ra-opts-table': ra_opts_table}
