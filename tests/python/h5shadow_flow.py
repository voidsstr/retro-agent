"""A small branch-aware dataflow over a preprocessed C build, for the h5 Glide shadow FIFO's
coverage test (test_h5_shadow_coverage.py): on every path to a card access, is the mirror empty?

The question it answers, per access: can the state just before it be D?

  C  this context's shadow is armed and the mirror holds nothing the card has not seen
  D  armed, and the mirror may hold bytes the card has not seen (a packet since the last drain)
  O  this context's shadow is off: every store goes straight to the card

Events, in token order inside an expression, and through the statements:
  a packet start (the __SF_ROOM marker at the top of GR_CHECK_FOR_ROOM)   C, D -> D   (O stays O)
  an indirect call (->f(), .f(), (*fp)(), t[i]())                        C, D -> D   (unknown: may write)
  a drain (_grShadowDrain, _grShadowWrap)                                C, D -> C   (O stays O)
  off (_grShadowClose, _grShadowTransport, _grShadowDisarm)              -> O
  the arm (_grShadowOpen)                                                -> C or O
  a call to a function of the build                                      its summary: the exit
                                                                         states for each entry state
  a card access (an access marker, or a hwc* call not named harmless)    reported when D can reach it

Statements: if/else, while, do, for, switch/case, break, continue, return, goto and labels, with
the join of the branches (a set union) and a fixpoint for loops and gotos. `if (0 ...)` and
`while (0)` are folded. A few conditions are known to leave this context's shadow off on one
branch (cond_rules, given by the caller with the reason each holds).

Function entries: a function an unseen caller can reach (exported, its address taken, the loader's
DllMain, named in minihwc) starts in D. Every other function starts in the join of the states at its
call sites in the build - so a helper called only while the shadow is off is judged as such.

This is a model, not a compiler: it reads token order inside an expression (no short-circuit), and
it trusts the token-level reading of calls. The tests that use it check what it found (functions,
accesses, drains) so a reading that silently loses code fails loudly.
"""
import bisect
import collections
import os
import re

LINEMARK = re.compile(r'^# (\d+) "([^"]*)"[^\n]*$', re.M)
STR = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
TOKRE = re.compile(r"(?P<id>[A-Za-z_]\w*)|(?P<num>\.?\d(?:[eEpP][+-]|[\w.])*)|"
                   r"(?P<p>->|\+\+|--|<<=|>>=|\.\.\.|&&|\|\||[<>=!+\-*/%&|^]=|<<|>>|[{}()\[\];:?,.~!+\-*/%&|^<>=#])")
KW = set("""if else while do for switch case default return break continue goto sizeof typeof __typeof__
__attribute__ __asm__ asm __asm __volatile__ volatile __declspec __extension__ _Pragma __inline__ __inline
inline static extern const struct union enum unsigned signed int long short char float double void register
__restrict__ __restrict __stdcall __cdecl __fastcall _Alignof __alignof__ _Static_assert __label__""".split())

ACCESS_MARK = "__SFA_"          # the access markers: __SFA_<macro> before every use of an access macro
PACKET_MARK = "__SF_ROOM"       # the packet-start marker at the top of GR_CHECK_FOR_ROOM

DRAIN_FNS = frozenset({"_grShadowDrain", "_grShadowWrap"})
OFF_FNS = frozenset({"_grShadowClose", "_grShadowTransport", "_grShadowDisarm"})
ON_FNS = frozenset({"_grShadowOpen"})
# the room hook and the packet end may copy, never always (mode 2); MakeRoom's own drains come before
# the packet's stores, which the packet marker already counts
NOEFFECT_FNS = frozenset({"_grShadowRoom", "_grShadowPacketEnd", "_grCommandTransportMakeRoom"})
# a call that reaches the card: minihwc (hwc*), the HAL (fxHal*, not in this build) and the PCI library (pci*)
ACCESS_CALL = re.compile(r"(?:hwc|fxHal|pci)[A-Z]")


class Fn:
    __slots__ = ("name", "file", "line", "tu", "toks", "a", "b", "ast", "where")


def key(f):
    return f"{f.name}@{f.file}:{f.line}"


def tokens_of(text, own=lambda path: not path.startswith("/usr/") and not path.startswith("<")):
    """The tokens of the build's own text (the compiler's headers skipped) and a where(pos) ->
    (file, line) map. Strings are blanked first, so a name inside one is never a call."""
    marks = [(m.end() + 1, int(m.group(1)), m.group(2)) for m in LINEMARK.finditer(text)]
    starts = [m[0] for m in marks]

    def where(off):
        i = bisect.bisect_right(starts, off) - 1
        st, line, fn = marks[i]
        return os.path.basename(fn), line + text.count("\n", st, off)

    toks = []
    for i, (st, _line, fn) in enumerate(marks):
        if not own(fn):
            continue
        end = marks[i + 1][0] - 1 if i + 1 < len(marks) else len(text)
        chunk = LINEMARK.sub(lambda m: " " * len(m.group(0)), text[st:end])
        chunk = STR.sub(lambda m: m.group(0)[0] + " " * (len(m.group(0)) - 2) + m.group(0)[-1], chunk)
        for m in TOKRE.finditer(chunk):
            toks.append((m.lastgroup, m.group(0), st + m.start()))
    return toks, where


def match(toks, i, o, c):
    d = 0
    for j in range(i, len(toks)):
        t = toks[j][1]
        if t == o:
            d += 1
        elif t == c:
            d -= 1
            if d == 0:
                return j
    raise ValueError(f"unbalanced {o}{c} from token {i}")


def match_back(toks, i, o, c):
    d = 0
    for j in range(i, -1, -1):
        t = toks[j][1]
        if t == c:
            d += 1
        elif t == o:
            d -= 1
            if d == 0:
                return j
    raise ValueError(f"unbalanced {o}{c} before token {i}")


def _fname(toks, a, b):
    """The name a definition's header declares (tokens a..b, b is its '{'), or None for a struct
    body or an initializer."""
    j = b - 1
    while j >= a:
        if toks[j][1] != ")":
            return None
        k = match_back(toks, j, "(", ")")
        if k >= 1 and toks[k - 1][1] in ("__attribute__", "__asm__", "asm", "__asm"):
            j = k - 2
            continue
        if k >= 1 and toks[k - 1][0] == "id" and toks[k - 1][1] not in KW:
            if any(t[1] == "=" for t in toks[a:k]):
                return None
            return toks[k - 1][1]
        return None
    return None


def functions(toks, where, tu):
    """Every function definition in a token list."""
    out = []
    i, n, hdr = 0, len(toks), 0
    while i < n:
        t = toks[i][1]
        if t == "{":
            j = match(toks, i, "{", "}")
            name = _fname(toks, hdr, i)
            if name:
                f = Fn()
                f.name, f.tu, f.toks, f.a, f.b, f.where = name, tu, toks, i + 1, j, where
                f.file, f.line = where(toks[i][2])
                f.ast = None
                for x in range(i + 1, j):
                    if toks[x][1] == "(" and toks[x + 1][1] == "{":
                        raise ValueError(f"{name}: a statement expression at {where(toks[x][2])} - not modelled")
                out.append(f)
            i = hdr = j + 1
            continue
        if t in (";", "}"):
            hdr = i + 1
        i += 1
    return out


class Parser:
    """Statements over a function body's tokens. Nodes: ("block", [..]), ("seq", [..]),
    ("expr", (a, b)), ("if", cond, then, else), ("while", cond, body), ("do", body, cond),
    ("for", init, cond, step, body), ("switch", cond, body), ("ret", (a, b)), ("break",),
    ("cont",), ("goto", label), ("label", name), ("case",)."""

    def __init__(self, toks):
        self.t = toks

    def tok(self, i):
        return self.t[i][1]

    def group(self, i):
        if self.tok(i) != "(":
            raise ValueError(f"expected ( at {self.t[i]}")
        j = match(self.t, i, "(", ")")
        return (i + 1, j), j + 1

    def block(self, a, b):
        out, i = [], a
        while i < b:
            s, i = self.stmt(i, b)
            out.append(s)
        return ("block", out)

    def until(self, i, b, stop=";"):
        d = 0
        for j in range(i, b):
            t = self.tok(j)
            if t in "([{":
                d += 1
            elif t in ")]}":
                d -= 1
            elif t == stop and d == 0:
                return j
        raise ValueError(f"no {stop} after {self.t[i]}")

    def labelled(self, node, i, b):
        nxt, k = self.stmt(i, b) if i < b else (("block", []), i)
        return ("seq", [node, nxt]), k

    def stmt(self, i, b):
        t = self.tok(i)
        if t == "{":
            j = match(self.t, i, "{", "}")
            return self.block(i + 1, j), j + 1
        if t == ";":
            return ("block", []), i + 1
        if t == "if":
            cond, i = self.group(i + 1)
            th, i = self.stmt(i, b)
            el = None
            if i < b and self.tok(i) == "else":
                el, i = self.stmt(i + 1, b)
            return ("if", cond, th, el), i
        if t == "while":
            cond, i = self.group(i + 1)
            body, i = self.stmt(i, b)
            return ("while", cond, body), i
        if t == "do":
            body, i = self.stmt(i + 1, b)
            if self.tok(i) != "while":
                raise ValueError(f"do without while at {self.t[i]}")
            cond, i = self.group(i + 1)
            return ("do", body, cond), i + 1
        if t == "for":
            (a, z), i2 = self.group(i + 1)
            s1 = self.until(a, z)
            s2 = self.until(s1 + 1, z)
            body, i = self.stmt(i2, b)
            return ("for", (a, s1), (s1 + 1, s2), (s2 + 1, z), body), i
        if t == "switch":
            cond, i = self.group(i + 1)
            body, i = self.stmt(i, b)
            return ("switch", cond, body), i
        if t == "return":
            j = self.until(i + 1, b)
            return ("ret", (i + 1, j)), j + 1
        if t == "break":
            return ("break",), i + 2
        if t == "continue":
            return ("cont",), i + 2
        if t == "goto":
            return ("goto", self.tok(i + 1)), i + 3
        if t == "case":
            d, j = 0, i + 1
            while True:
                x = self.tok(j)
                if x == "?":
                    d += 1
                elif x == ":":
                    if d == 0:
                        break
                    d -= 1
                j += 1
            return self.labelled(("case",), j + 1, b)
        if t == "default" and self.tok(i + 1) == ":":
            return self.labelled(("case",), i + 2, b)
        if self.t[i][0] == "id" and t not in KW and i + 1 < b and self.tok(i + 1) == ":":
            return self.labelled(("label", t), i + 2, b)
        j = self.until(i, b)
        return ("expr", (i, j)), j + 1


def join(*states):
    out = {}
    for s in states:
        for k, v in s.items():
            if k not in out:
                out[k] = v
    return out


def _const(txt):
    """A condition the compiler folds: True, False, or None."""
    if re.fullmatch(r"\(*0\)*(&&.*)?", txt):
        return False
    if txt == "" or re.fullmatch(r"\(*1\)*(\|\|.*)?", txt):
        return True
    return None


class Flow:
    def __init__(self, fns, harmless, cond_rules, is_access_fn=lambda n: ACCESS_CALL.match(n) is not None):
        self.byname, self.bytu = {}, collections.defaultdict(dict)
        for f in fns:
            self.bytu[f.tu][f.name] = f
            self.byname.setdefault(f.name, f)
        self.harmless = frozenset(harmless)
        self.cond_rules = tuple((re.compile(rx), branch) for rx, branch, _why in cond_rules)
        self.is_access_fn = is_access_fn
        self.summ = {}           # key -> {entry letter: frozenset of exit letters}
        self.unsound = set()     # (file, line, function, what): a cleaning event the model cannot be sure runs
        self.sites = None        # key -> the joined state at its call sites (during the entry pass)
        self._ev = {}
        for f in fns:
            if f.ast is None:
                f.ast = Parser(f.toks).block(f.a, f.b)

    def callee(self, f, name):
        return self.bytu[f.tu].get(name) or self.byname.get(name)

    def events(self, f, rng):
        cached = self._ev.get((id(f), rng))
        if cached is not None:
            return cached
        a, b = rng
        toks, out, i = f.toks, [], a
        while i < b:
            k, t, pos = toks[i]
            nxt = toks[i + 1][1] if i + 1 < b else ""
            if k == "id" and t.startswith(ACCESS_MARK):
                out.append(("acc", t[len(ACCESS_MARK):], pos, i))
            elif t == PACKET_MARK:
                out.append(("w", "a packet", pos, i))
            elif k == "id" and nxt == "(":
                prev = toks[i - 1][1] if i > a else ""
                if prev in ("->", "."):
                    out.append(("w", f"an indirect call {t}()", pos, i))
                elif t in KW or t.startswith("__builtin"):
                    pass
                elif t in DRAIN_FNS:
                    out.append(("drain", t, pos, i))
                elif t in OFF_FNS:
                    out.append(("off", t, pos, i))
                elif t in ON_FNS:
                    out.append(("on", t, pos, i))
                elif t in NOEFFECT_FNS:
                    pass
                elif self.is_access_fn(t):
                    if t not in self.harmless:
                        out.append(("acc", t, pos, i))
                elif self.callee(f, t) is not None:
                    out.append(("call", t, pos, i))
            elif t == "(" and i > a and toks[i - 1][1] in (")", "]"):
                # (*fp)(...) or table[i](...); a cast "(T *)(x)" does not start with '*'
                if toks[i - 1][1] == "]" or toks[match_back(toks, i - 1, "(", ")") + 1][1] == "*":
                    out.append(("w", "an indirect call", pos, i))
            i += 1
        self._ev[(id(f), rng)] = out
        return out

    def cleans(self, kind, what, f):
        """an event after which D cannot remain: the model must be sure it runs"""
        if kind in ("drain", "off", "on"):
            return True
        if kind == "call":
            g = self.callee(f, what)
            return "D" not in self.summ.get(key(g), {}).get("D", {"D"})
        return False

    def run_events(self, f, rng, st, rep, top=False):
        a, b = rng
        cut = next((j for j in range(a, b) if f.toks[j][1] in ("&&", "||", "?")), b)
        for kind, what, pos, ti in self.events(f, rng):
            if rep is not None and self.cleans(kind, what, f) and (
                    ti >= cut or (kind != "call" and (not top or ti != a))):
                # after a short-circuit or a ?: in its expression, or a drain that is not a statement
                # of its own: the code may skip it while the model counts it
                fl, ln = f.where(pos)
                self.unsound.add((fl, ln, f.name, what))
            if not st:
                return st
            if kind == "acc":
                if rep is not None and "D" in st:
                    rep.setdefault(pos, (what, st["D"]))
            elif kind == "w":
                fl, ln = f.where(pos)
                st = {("O" if x == "O" else "D"): (v if x == "O" else f"{what} at {fl}:{ln}")
                      for x, v in st.items()}
            elif kind == "drain":
                st = {("O" if x == "O" else "C"): None for x in st}
            elif kind == "off":
                st = {"O": None}
            elif kind == "on":
                st = {"C": None, "O": None}
            elif kind == "call":
                g = self.callee(f, what)
                fl, ln = f.where(pos)
                if self.sites is not None:
                    cur = self.sites.setdefault(key(g), {})
                    for x, v in st.items():
                        cur.setdefault(x, f"a call from {f.name}() at {fl}:{ln}" if x == "D" else None)
                s = self.summ.get(key(g), {})
                writes = "D" in s.get("C", ())
                new = {}
                for x, v in st.items():
                    for y in s.get(x, ()):
                        if y not in new:
                            new[y] = None if y != "D" else (f"{what}() at {fl}:{ln}" if writes or x != "D" else v)
                st = new
        return st

    def branch(self, f, rng, st, taken):
        if not st:
            return st
        a, b = rng
        txt = "".join(t[1] for t in f.toks[a:b])
        c = _const(txt)
        if c is not None and c != taken:
            return {}
        for rx, br in self.cond_rules:
            if br == taken and rx.fullmatch(txt):
                return {"O": None}
        return st

    def stmt(self, f, n, st, ctx, rep):
        k = n[0]
        if k in ("block", "seq"):
            for s in n[1]:
                st = self.stmt(f, s, st, ctx, rep)
            return st
        if k == "expr":
            return self.run_events(f, n[1], st, rep, top=True)
        if k == "if":
            s = self.run_events(f, n[1], st, rep)
            t = self.stmt(f, n[2], self.branch(f, n[1], s, True), ctx, rep)
            e = self.branch(f, n[1], s, False)
            if n[3] is not None:
                e = self.stmt(f, n[3], e, ctx, rep)
            return join(t, e)
        if k in ("while", "do", "for"):
            if k == "for":
                st = self.run_events(f, n[1], st, rep)
                cond, body, step = n[2], n[4], n[3]
            elif k == "while":
                cond, body, step = n[1], n[2], None
            else:
                cond, body, step = n[2], n[1], None
            head = dict(st)
            for _ in range(16):
                lc = {"brk": {}, "cont": {}}
                c2 = dict(ctx, loop=lc, brk=lc["brk"])
                if k == "do":
                    sb = self.stmt(f, body, head, c2, rep)
                    sc = self.run_events(f, cond, join(sb, lc["cont"]), rep)
                    new = join(st, self.branch(f, cond, sc, True))
                else:
                    sc = self.run_events(f, cond, head, rep)
                    sb = self.stmt(f, body, self.branch(f, cond, sc, True), c2, rep)
                    sb = join(sb, lc["cont"])
                    if step is not None:
                        sb = self.run_events(f, step, sb, rep)
                    new = join(st, sb)
                if set(new) <= set(head):
                    break
                head = join(head, new)
            else:
                raise AssertionError(f"{f.name}: a loop did not settle")
            return join(self.branch(f, cond, sc, False), lc["brk"])
        if k == "switch":
            s = self.run_events(f, n[1], st, rep)
            brk = {}
            out = self.stmt(f, n[2], {}, dict(ctx, sw=s, brk=brk), rep)
            return join(out, brk, s)
        if k == "case":
            return join(st, ctx.get("sw", {}))
        if k == "label":
            return join(st, ctx["labels"].get(n[1], {}))
        if k == "ret":
            s = self.run_events(f, n[1], st, rep)
            ctx["exit"].update(join(ctx["exit"], s))
            return {}
        if k == "break":
            ctx["brk"].update(join(ctx["brk"], st))
            return {}
        if k == "cont":
            ctx["loop"]["cont"].update(join(ctx["loop"]["cont"], st))
            return {}
        if k == "goto":
            g = ctx["gotos"]
            g[n[1]] = join(g.get(n[1], {}), st)
            return {}
        raise AssertionError(k)

    def analyze(self, f, entry, rep):
        """The exit states of `f` entered in `entry`; accesses that D reaches go in `rep`."""
        labels = {}
        for _ in range(16):
            ctx = {"exit": {}, "gotos": {}, "labels": labels, "brk": {}}
            out = self.stmt(f, f.ast, dict(entry), ctx, rep)
            grow = False
            for lab, s in ctx["gotos"].items():
                if not set(s) <= set(labels.get(lab, {})):
                    labels[lab] = join(labels.get(lab, {}), s)
                    grow = True
            if not grow:
                return join(ctx["exit"], out)
        raise AssertionError(f"{f.name}: the gotos did not settle")


def exported(all_toks):
    """Names declared __attribute__((dllexport)) (glide.h's prototypes carry it, the definitions
    do not; the link's --output-def exports exactly these)."""
    out = set()
    for toks in all_toks:
        n = len(toks)
        for i, (_k, t, _pos) in enumerate(toks):
            if t != "dllexport":
                continue
            j = i + 1
            while j < n and toks[j][1] not in (";", "{"):
                if toks[j][1] == "__attribute__":
                    j = match(toks, j + 1, "(", ")") + 1
                    continue
                if toks[j][0] == "id" and j + 1 < n and toks[j + 1][1] == "(" and toks[j][1] not in KW:
                    out.add(toks[j][1])
                    break
                j += 1
    return out


def roots(uniq, all_toks, minihwc_text):
    """key -> why, for the functions an unseen caller can reach."""
    names = {f.name for f in uniq.values()}
    ref = collections.Counter()
    for toks in all_toks:
        for i, (k, t, _pos) in enumerate(toks):
            if k == "id" and t in names and (i + 1 >= len(toks) or toks[i + 1][1] != "("):
                ref[t] += 1
    exp = exported(all_toks)
    out = {}
    for k, f in uniq.items():
        why = None
        if f.name == "DllMain":
            why = "the loader"
        elif f.name in exp:
            why = "exported"
        elif ref[f.name]:
            why = "its address is taken"
        elif re.search(r"\b" + re.escape(f.name) + r"\b", minihwc_text):
            why = "named in minihwc"
        if why:
            out[k] = why
    return out


def run(texts, minihwc_text, harmless, cond_rules):
    """texts: {tu: preprocessed text}. Returns a dict: functions (unique definitions), roots,
    entries, dead (never reached), accesses (reached, with their state), uncovered, drains
    (reached drain sites), packets (reached packet starts)."""
    fns, all_toks, outside = [], [], []     # outside: a marker in no function body
    for tu in sorted(texts):
        toks, where = tokens_of(texts[tu])
        all_toks.append(toks)
        mine = functions(toks, where, tu)
        fns += mine
        inside = set()
        for f in mine:
            inside.update(range(f.a, f.b))
        for i, (k, t, pos) in enumerate(toks):
            if i in inside:
                continue
            if t.startswith(ACCESS_MARK) or t == PACKET_MARK:   # code the function finder lost
                outside.append((*where(pos), t))
    uniq = {}
    for f in fns:
        uniq.setdefault(key(f), f)
    flow = Flow(fns, harmless, cond_rules)
    for _ in range(64):                                     # the summaries' fixpoint
        changed = False
        for k, f in uniq.items():
            s = {x: frozenset(flow.analyze(f, {x: ("the function's entry" if x == "D" else None)}, None))
                 for x in "CDO"}
            if flow.summ.get(k) != s:
                flow.summ[k] = s
                changed = True
        if not changed:
            break
    else:
        raise AssertionError("the summaries did not settle")
    rs = roots(uniq, all_toks, minihwc_text)
    ent = {k: ({"D": f"an outside caller ({rs[k]})"} if k in rs else {}) for k in uniq}
    for _ in range(64):                                     # the entries' fixpoint
        flow.sites = {}
        for k, f in uniq.items():
            if ent[k]:
                flow.analyze(f, ent[k], None)
        new = {k: (ent[k] if k in rs else join(ent[k], flow.sites.get(k, {}))) for k in uniq}
        flow.sites = None
        if all(set(new[k]) == set(ent[k]) for k in uniq):
            break
        ent = new
    else:
        raise AssertionError("the entry states did not settle")
    uncovered, accesses, drains, packets = [], [], set(), set()
    flow.unsound = set()
    for k, f in uniq.items():
        if not ent[k]:
            continue
        rep = {}
        flow.analyze(f, ent[k], rep)
        for pos, (what, prov) in rep.items():
            fl, ln = f.where(pos)
            uncovered.append((fl, ln, f.name, what, prov))
        for kind, what, pos, _ti in flow.events(f, (f.a, f.b)):
            fl, ln = f.where(pos)
            if kind == "acc":
                accesses.append((fl, ln, f.name, what))
            elif kind == "drain":
                drains.add((fl, f.name, what))
            elif kind == "w" and what == "a packet":
                packets.add((fl, ln, f.name))
    dead_acc = collections.Counter()
    for k in uniq:
        if not ent[k]:
            f = uniq[k]
            for kind, what, pos, _ti in flow.events(f, (f.a, f.b)):
                if kind == "acc":
                    dead_acc[(f.file, f.name)] += 1
    return {"functions": uniq, "roots": rs, "entries": ent,
            "dead": sorted(k for k in uniq if not ent[k]), "dead_accesses": dict(dead_acc),
            "uncovered": sorted(set(uncovered)), "accesses": sorted(set(accesses)),
            "drains": drains, "packets": packets, "summaries": flow.summ,
            "unsound": sorted(flow.unsound), "outside": sorted(set(outside))}
