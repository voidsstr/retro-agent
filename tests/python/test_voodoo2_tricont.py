"""Our Voodoo 2 Glide 2: the vertex continuation in the asm triangle setup (opt-in).

Fork voidsstr/retro3dfx-glide branch `voodoo2-g3` 7ab0eb3, built by
voodoo-cleanroom/voodoo2/build-v2.sh as glide2x_v2_tc.dll (make V2_TRICONT=1),
_tcs (=2) and _tcn (=3). Default build: none of it.

The setup unit keeps the last triangle's three vertices in slots s0 s1 s2. A
one-vertex packet 3 with a draw command (DDDDDD) makes (s0 s2 c) in fan mode or
(s1 s2 c) in strip mode. When a and b ARE two of those vertices - by value,
because 3dfx's MiniGL reuses one small vertex array - xdraw2.inc sends only c.

Measured (voodoo-cleanroom/voodoo2/README.md, "Fewer FIFO words per triangle"):
in 86Box _tc's frames were 123 pixels off plain asm, each 1 LSB, all at a y tie
where 86Box's age-ordered slots round differently; _tcn, which refuses a y tie,
matched plain asm in every pixel. So every continued triangle was the right
one. Real hardware: unmeasured (.243 plan tc1220).

What this pins:
- the continuation header (mask and command bits, from cvgdefs.h/fxglide.h);
- the slot rotation, run from the asm source against the setup unit's shift
  model, with the records kept by value;
- that the chip never culls a continued triangle (GLIDE_TRI_CULLING=1 keeps the
  cull bit out of triPacketHdr, which the continuation header is made from);
- that every C packet-3 sender, a clear, a swap, a data-list rebuild, an open,
  a close and a shutdown forget the slots;
- that the compare routine returns with a plain RET (xos.inc's `ret` macro is
  the proc's RET 12) - in the source and in the built DLL;
- that the default build carries none of it.

Reads the fork at fork_source_support.V2_PIN, from the gitignored clone under
voodoo-cleanroom/build/retro3dfx-glide-v2, and SKIPS loudly when there is none.
"""
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
# The fork's source AT fss.V2_PIN: the clone's working tree when its HEAD contains the
# pin, else that commit exported from the clone's object store (fss.v2_fork) - so a
# clone on an older branch tests the pinned source instead of failing on what it lacks.
FORK, FORK_GIT, FORK_WHY = fss.v2_fork(CR.parent)
SRC = FORK / "glide2x/cvg/glide/src" if FORK else None
OUT = CR / "voodoo2/out"
OUT_WHY = fss.v2_out_why(OUT, FORK_GIT)    # DLLs built from a tree older than the pin


def src(name):
    if SRC is None:
        pytest.skip(FORK_WHY + " - Voodoo 2 continuation NOT checked")
    p = SRC / name if (SRC / name).is_file() else SRC.parent.parent / "incsrc" / name
    return p.read_text(errors="replace")


def inc():
    # never skipped for a missing GLIDE_TRI_CONT: SRC holds the pin (7ab0eb3) or later
    return src("xdraw2.inc")


def block(text, start, end):
    """text from the line holding `start` up to (not including) the next line holding `end`"""
    lines = text.splitlines()
    i = next(n for n, l in enumerate(lines) if start in l)
    j = next(n for n in range(i + 1, len(lines)) if end in lines[n])
    return lines[i:j]


def code(line):
    return line.split(";", 1)[0].strip()


# ---- the default build is unchanged --------------------------------------------

def test_continuation_is_off_unless_asked_for():
    a = src("xdraw2.asm")
    for name in ("GLIDE_TRI_CONT", "GLIDE_TRI_CONT_SWAP", "GLIDE_TRI_CONT_NOTIE"):
        assert re.search(r"%%ifndef %s\n%%define %s 0\n%%endif" % (name, name), a), name
    mk = src("Makefile.mingw")
    assert "ifeq ($(V2_TRICONT),1)" in mk and "-DGLIDE_TRI_CONT=1" in mk
    assert re.search(r"V2_TRICONT\),2\)\n\s*CDEFS \+= -DGLIDE_TRI_CONT=1 -DGLIDE_TRI_CONT_SWAP=1", mk)
    assert re.search(r"V2_TRICONT\),3\)\n\s*CDEFS \+= -DGLIDE_TRI_CONT=1 -DGLIDE_TRI_CONT_NOTIE=1", mk)
    # the CDEFS reach nasm, or the switch would build C hooks with no asm behind them
    assert "ASFLAGS += $(CDEFS)" in mk


# ---- the header ------------------------------------------------------------------

def _defs():
    """the packet-3 fields from cvgdefs.h and the setup-mode bits from fxglide.h,
    evaluated the way the C preprocessor would (UL suffixes dropped, BIT(n))"""
    cvg = src("cvgdefs.h")
    fx = src("fxglide.h")
    raw = {}
    for m in re.finditer(r"^#\s*define\s+(SSTCP_\w+)\s+(.+)$", cvg, re.M):
        raw.setdefault(m.group(1), m.group(2).split("/*")[0].split("//")[0].strip())
    D = {}

    def val(name):
        if name not in D:
            expr = re.sub(r"\b(0x[0-9A-Fa-f]+|\d+)UL\b", r"\1", raw[name])
            expr = re.sub(r"\bBIT\((\d+)\)", r"(1<<\1)", expr)
            for dep in set(re.findall(r"\bSSTCP_\w+", expr)):
                val(dep)
            D[name] = eval(expr, {"__builtins__": {}}, dict(D))
        return D[name]

    for name in ("SSTCP_PKT3_CMD_SHIFT", "SSTCP_PKT3_NUMVERTEX_SHIFT", "SSTCP_PKT3_PMASK_SHIFT",
                 "SSTCP_PKT3_SMODE_SHIFT", "SSTCP_PKT3_PACKEDCOLOR", "SSTCP_PKT3_DDDDDD",
                 "SSTCP_PKT3_BDDBDD", "SSTCP_PKT3_CMD", "SSTCP_PKT3_NUMVERTEX", "SSTCP_PKT3_SMODE"):
        val(name)
    for name in ("kSetupFan", "kSetupCullEnable", "kSetupPingPongDisable"):
        D[name] = int(re.search(r"\b%s\s*=\s*(0x[0-9A-Fa-f]+)" % name, fx).group(1), 16)
    return D


def test_continuation_header_is_one_vertex_ddddd_with_the_triangles_own_parameters():
    D = _defs()
    s = inc()
    send = [code(l) for l in block(s, ".__tcSend:", ".__tcFull:")]
    assert "mov eax, [gc + triPacketHdr]".replace(" ", "") in [l.replace(" ", "") for l in send]
    mask = int(re.search(r"and\s+eax,\s*0([0-9A-Fa-f]+)h", "\n".join(send)).group(1), 16)
    fan = [code(l) for l in block(s, ".__tcFan:", ".__tcStrip:")]
    strip = [code(l) for l in block(s, ".__tcStrip:", ".__tcSend:")]
    fan_or = int(re.search(r"mov\s+edx,\s*([0-9A-Fa-f]+)h", "\n".join(fan)).group(1), 16)
    strip_or = int(re.search(r"mov\s+edx,\s*([0-9A-Fa-f]+)h", "\n".join(strip)).group(1), 16)

    fanbit = D["kSetupFan"] << D["SSTCP_PKT3_SMODE_SHIFT"]
    one = 1 << D["SSTCP_PKT3_NUMVERTEX_SHIFT"]
    # the mask clears exactly the command, the vertex count and the fan bit ...
    cleared = ~mask & 0xFFFFFFFF
    assert cleared == D["SSTCP_PKT3_CMD"] | D["SSTCP_PKT3_NUMVERTEX"] | fanbit, hex(cleared)
    # ... so the packet type, the parameter mask, packed colour and the rest of the setup
    # mode the triangle's header carries all go through untouched
    assert mask & 0x7 == 0x7
    assert mask & D["SSTCP_PKT3_PACKEDCOLOR"]
    assert mask & (0xFFF << D["SSTCP_PKT3_PMASK_SHIFT"]) == 0xFFF << D["SSTCP_PKT3_PMASK_SHIFT"]
    assert fan_or == D["SSTCP_PKT3_DDDDDD"] | one | fanbit == 0x400050
    assert strip_or == D["SSTCP_PKT3_DDDDDD"] | one == 0x50
    # the old buggy-looking alternatives this replaces: a BDDBDD would restart the strip
    assert D["SSTCP_PKT3_BDDBDD"] == 0 and fan_or & D["SSTCP_PKT3_CMD"] != D["SSTCP_PKT3_BDDBDD"]
    # one vertex: vOffset starts at c
    assert re.search(r"mov\s+vOffset,\s*12", "\n".join(send))


def test_the_chip_never_culls_a_continued_triangle():
    """With culling on, Glide's header would ask the chip to cull with strip ping-pong on.
    86Box toggles its ping-pong after every triangle (vid_voodoo_reg.c sDrawTriCMD) and
    MAME's model flips the sign on strip parity, so either would cull a continued triangle
    that Glide's software test accepted. GLIDE_TRI_CULLING=1 keeps the cull bit out of
    triPacketHdr - independent triangles are culled in software before .__triBegin - and
    the continuation header is made from triPacketHdr, never from cullStripHdr."""
    D = _defs()
    mk = src("Makefile.mingw")
    assert "-DGLIDE_TRI_CULLING=1" in mk
    g = src("gglide.c")
    body = g.split("_grUpdateTriPacketHdr(FxU32 paramMask, \n                      const GrCullMode_t cullMode)\n{", 1)[1]
    body = body.split("\n}\n", 1)[0]
    assert "#if GLIDE_TRI_CULLING" in body
    assert "gc->cmdTransportInfo.triPacketHdr &= ~(kSetupCullEnable << SSTCP_PKT3_SMODE_SHIFT);" in body
    s = inc()
    assert "cullStripHdr" not in "\n".join(block(s, "%IF GLIDE_TRI_CONT", ".__tcFull:"))
    # the software test sits before .__triBegin in the culling procs
    lines = s.splitlines()
    tb = [n for n, l in enumerate(lines) if l.startswith(".__triBegin:")][-1]
    cull_test = [n for n, l in enumerate(lines) if "xor     intArea, cull" in l]
    assert cull_test and cull_test[-1] < tb
    # and the continuation mask cannot set the cull bit: it only clears, then ORs DDDDDD bits
    cull_bit = D["kSetupCullEnable"] << D["SSTCP_PKT3_SMODE_SHIFT"]
    assert not (0x400050 | 0x50) & cull_bit


# ---- the slot rotation, run from the source against the setup unit -----------------

def _rotation(label, end):
    """the permutation the asm applies to v2tc_s at `label`, read from its movs
    (the NOTIE guard, which only reads y and jumps away, is skipped)"""
    out, skip = [], False
    for l in block(inc(), label, end):
        c = code(l)
        if c.startswith("%IF GLIDE_TRI_CONT_NOTIE"):
            skip = True
        elif skip and c.startswith("%ENDIF"):
            skip = False
        elif not skip and "v2tc_s" in c:
            out.append(c)
    regs, v2tc_s = {}, {0: "s0", 4: "s1", 8: "s2"}
    for c in out:
        m = re.match(r"mov\s+(\w+),\s*\[v2tc_s \+ (\d+)\]$", c)
        if m:
            regs[m.group(1)] = v2tc_s[int(m.group(2))]
            continue
        m = re.match(r"mov\s+\[v2tc_s \+ (\d+)\],\s*(\w+)$", c)
        assert m, "unexpected v2tc_s access at %s: %r" % (label, c)
        v2tc_s[int(m.group(1))] = regs[m.group(2)]
    return [v2tc_s[0], v2tc_s[4], v2tc_s[8]]


def test_rotations_read_from_the_source():
    assert _rotation(".__tcFan:", ".__tcStrip:") == ["s0", "s2", "s1"]
    assert _rotation(".__tcStrip:", ".__tcSend:") == ["s1", "s2", "s0"]


def _sim(swap, rng, steps=4000):
    """Drive the asm's decision and rotation (fan/strip perms from the source) and a
    setup unit with MAME's shift model side by side, with C senders and other boards
    in between. The chip must draw what was asked, every time."""
    fan_p = _rotation(".__tcFan:", ".__tcStrip:")
    strip_p = _rotation(".__tcStrip:", ".__tcSend:")
    idx = {"s0": 0, "s1": 1, "s2": 2}
    pool = [(rng.randrange(4), rng.randrange(4), rng.randrange(2)) for _ in range(10)]  # x, y, colour
    rec = {0: None, 1: None, 2: None}   # record storage, by record id
    s = [0, 1, 2]                       # v2tc_s: slot -> record id
    v2tc_gc = 0
    chip = {1: [None] * 3, 2: [None] * 3}
    taken = {"fan": 0, "strip": 0, "full": 0}
    prev = None
    for _ in range(steps):
        r = rng.random()
        if r < 0.03:                    # a C packet-3 sender (a line, an AA edge, a strip)
            v2tc_gc = 0
            chip[1] = [rng.choice(pool) for _ in range(3)]
            continue
        gc = 2 if r < 0.05 else 1       # now and then the other board
        if prev and rng.random() < 0.7: # make continuations likely: share an edge, by VALUE
            a0, b0, c0 = prev
            a, b = rng.choice([(a0, c0), (b0, c0), (c0, b0), (c0, a0), (a0, b0)])
        else:
            a, b = rng.choice(pool), rng.choice(pool)
        c = rng.choice(pool)
        prev = (a, b, c)
        kind = None
        if v2tc_gc == gc:
            R = [rec[s[0]], rec[s[1]], rec[s[2]]]
            if a == R[0] and b == R[2]:
                kind = "fan"
            elif swap and a == R[2] and b == R[1]:
                kind = "strip"
            elif swap and a == R[2] and b == R[0]:
                kind = "fan"
            elif a == R[1] and b == R[2]:
                kind = "strip"
        if kind is None:
            v2tc_gc = gc
            for n, v in enumerate((a, b, c)):  # vOffset 4 8 12 -> [v2tc_s - 4 + vOffset]
                rec[s[n]] = v
            chip[gc] = [a, b, c]               # begin a, draw b, draw c: (a b c) either mode
            drawn = (a, b, c)
            taken["full"] += 1
        else:
            perm = fan_p if kind == "fan" else strip_p
            s = [s[idx[p]] for p in perm]
            rec[s[2]] = c                       # vOffset 12 -> [v2tc_s + 8]
            sv = chip[gc]
            sv = [sv[0], sv[2], c] if kind == "fan" else [sv[1], sv[2], c]
            chip[gc] = sv
            drawn = tuple(sv)
            taken[kind] += 1
        # the chip draws the triangle asked for: in the same order without the swap
        # patterns, the same three vertices with them (the chip does not cull a
        # continued triangle, so its winding is free)
        if swap:
            assert sorted(drawn) == sorted((a, b, c))
        else:
            assert drawn == (a, b, c)
        # and the records say what the setup unit holds
        assert [rec[s[0]], rec[s[1]], rec[s[2]]] == chip[gc]
    return taken


@pytest.mark.parametrize("swap", [False, True])
def test_continued_triangles_are_the_triangles_asked_for(swap):
    taken = _sim(swap, random.Random(1220 + swap))
    assert taken["fan"] > 200 and taken["strip"] > 200 and taken["full"] > 200, taken


def _decisions(swap):
    """Run the asm's match code (from `%IF GLIDE_TRI_CONT` after .__triBegin to .__tcFan:)
    symbolically, both ways at every branch, and return each way it can reach .__tcFan or
    .__tcStrip with the full compares that said "equal" on the way: {(vertex, slot)}."""
    lines = inc().splitlines()
    tb = [n for n, l in enumerate(lines) if l.startswith(".__triBegin:")][-1]
    assert code(lines[tb + 1]) == "%IF GLIDE_TRI_CONT"
    end = next(n for n in range(tb, len(lines)) if lines[n].startswith(".__tcFan:"))
    prog, keep = [], [True]
    for l in lines[tb + 2:end]:
        c = code(l)
        if c.startswith("%IF"):
            keep.append(keep[-1] and (swap if "GLIDE_TRI_CONT_SWAP" in c else True))
        elif c.startswith("%ENDIF"):
            keep.pop()
        elif c and keep[-1]:
            prog.append(c)
    labels = {c[:-1]: n for n, c in enumerate(prog) if c.endswith(":")}
    out = []

    def run(pc, R, eqs, xeq, flag, steps):
        assert steps < 200, "the match code loops"
        while pc < len(prog):
            c = prog[pc]
            m = re.match(r"(je|jne|jmp)\s+(\.__tc\w+)$", c)
            if m:
                op, tgt = m.groups()
                if op == "jmp":
                    taken = [True]
                else:
                    taken = [True, False]
                for t in taken:
                    cond = (op == "je") == t if op != "jmp" else None
                    e2, x2 = set(eqs), set(xeq)
                    if flag and op != "jmp":
                        kind, v, sl = flag
                        if kind == "full":
                            if cond:
                                e2.add((v, sl))
                            elif (v, sl) in eqs:
                                continue          # infeasible: it was equal before
                        elif kind == "x":
                            if cond:
                                x2.add((v, sl))
                            elif (v, sl) in eqs:
                                continue
                    if op != "jmp" and not t:
                        run(pc + 1, dict(R), e2, x2, None, steps + 1)
                        continue
                    if tgt in (".__tcFan", ".__tcStrip", ".__tcFull"):
                        out.append((tgt[5:].lower(), frozenset(e2), frozenset(x2)))
                    else:
                        run(labels[tgt] + 1, dict(R), e2, x2, None, steps + 1)
                return
            if c.endswith(":"):
                pc += 1
                continue
            m = re.match(r"mov\s+(\w+),\s*\[esp \+ _v([ab])\$\]$", c)
            if m:
                R[m.group(1)] = m.group(2)
            elif re.match(r"mov\s+(\w+),\s*\[v2tc_s \+ (\d+)\]$", c):
                r, k = re.match(r"mov\s+(\w+),\s*\[v2tc_s \+ (\d+)\]$", c).groups()
                R[r] = "s%d" % (int(k) // 4)
            elif re.match(r"mov\s+eax,\s*\[(\w+) \+ x\]$", c):
                R["eax"] = ("x", R[re.match(r"mov\s+eax,\s*\[(\w+) \+ x\]$", c).group(1)])
            elif re.match(r"mov\s+(\w+),\s*(\w+)$", c):
                d, sreg = re.match(r"mov\s+(\w+),\s*(\w+)$", c).groups()
                R[d] = R.get(sreg)
            elif c == "mov     eax, [v2tc_gc]".replace("     ", " ") or re.match(r"mov\s+eax,\s*\[v2tc_gc\]$", c):
                R["eax"] = "gc"
            elif re.match(r"cmp\s+eax,\s*gc$", c):
                flag = ("gc", None, None)
            elif re.match(r"cmp\s+eax,\s*\[(\w+)\]$", c):
                r = re.match(r"cmp\s+eax,\s*\[(\w+)\]$", c).group(1)
                flag = ("x", R["eax"][1], R[r])
            elif re.match(r"call\s+\.__tcCmpVtx$", c):
                flag = ("full", R["edx"], R["edi"])
                for r in ("eax", "ebx", "ecx", "edi"):
                    R[r] = None
            else:
                raise AssertionError("instruction the model does not know: %r" % c)
            pc += 1
        out.append(("fan", frozenset(eqs), frozenset(xeq)))   # fell into .__tcFan:

    run(0, {}, set(), set(), None, 0)
    return out


@pytest.mark.parametrize("swap,table", [
    (False, {("fan", (("a", "s0"), ("b", "s2"))), ("strip", (("a", "s1"), ("b", "s2")))}),
    (True, {("fan", (("a", "s0"), ("b", "s2"))), ("strip", (("a", "s1"), ("b", "s2"))),
            ("strip", (("a", "s2"), ("b", "s1"))), ("fan", (("a", "s2"), ("b", "s0")))}),
])
def test_asm_continues_only_on_a_full_match_of_a_and_b(swap, table):
    paths = _decisions(swap)
    reached = set()
    for kind, eqs, xeq in paths:
        if kind == "full":
            continue
        # every way into .__tcFan/.__tcStrip carries one of that outcome's patterns as
        # FULL compares (an x that matched is a filter, never a reason). A path may carry
        # more: a matched s0 in full, b missed s2, and the strip check then found a == s1
        # too - two slots holding one vertex. That is still the right triangle.
        pats = [pat for k, pat in table if k == kind and set(pat) <= eqs]
        assert pats, (kind, sorted(eqs), sorted(xeq))
        reached.update((kind, pat) for pat in pats if set(pat) == eqs)
    # and every pattern of the variant is taken by some path with nothing else matching
    assert reached == table
    assert any(kind == "full" for kind, _, _ in paths)


def test_a_record_kept_by_address_would_draw_the_wrong_triangle():
    """The failure the by-value compare exists for: MiniGL rewrites one vertex array in
    place, so a vertex at the SAME address as a slot's can hold other values (724,133
    times in demo1, FANSTAT). Matching addresses would continue with the old vertex."""
    slot_vertex = {"addr": 0x1000, "value": (1, 2, 0)}
    new_vertex = {"addr": 0x1000, "value": (3, 2, 0)}
    assert slot_vertex["addr"] == new_vertex["addr"]
    assert slot_vertex["value"] != new_vertex["value"]
    # the asm compares the record's words with the vertex's, never pointers
    body = "\n".join(code(l) for l in block(inc(), ".__tcCmpVtx:", ".__tcCmpOut:"))
    assert re.search(r"cmp\s+eax,\s*\[edi \+ 0\]", body)       # x against the record
    assert re.search(r"cmp\s+ebx,\s*\[edi \+ 4\]", body)       # y
    assert "cmp     edx, edi".replace(" ", "") not in body.replace(" ", "")


def test_notie_guard_comes_before_the_rotation():
    """=3 refuses a continuation when two of a b c share a y. The guard must sit before
    the slot map rotates, or a refused continuation would leave the records rotated
    while the full triangle overwrote them."""
    for label, end in ((".__tcFan:", ".__tcStrip:"), (".__tcStrip:", ".__tcSend:")):
        lines = [code(l) for l in block(inc(), label, end)]
        g = lines.index("%IF GLIDE_TRI_CONT_NOTIE")
        first_rot = next(n for n, l in enumerate(lines) if "[v2tc_s" in l)
        assert g < first_rot
        guard = lines[g:lines.index("%ENDIF", g)]
        assert sum(1 for l in guard if re.match(r"je\s+\.__tcFull", l)) == 3


# ---- forgetting -----------------------------------------------------------------

def test_forget_is_defined_where_every_variant_sees_it():
    fx = src("fxglide.h")
    lines = fx.splitlines()
    n = next(i for i, l in enumerate(lines) if l.startswith("#define V2TC_FORGET() (v2tc_gc = 0)"))
    depth, stack = 0, []
    for l in lines[:n]:
        t = l.strip()
        if t.startswith("#if"):
            stack.append(t)
        elif t.startswith("#endif"):
            stack.pop()
    # the C variant compiles no dispatch block: the first build failed to link here
    assert not any("GLIDE_DISPATCH_SETUP" in t for t in stack), stack
    assert stack[-1] == "#if GLIDE_TRI_CONT"


def test_every_c_packet3_sender_forgets_the_slots():
    fx = src("fxglide.h")
    for macro in ("#define TRI_PACKET_BEGIN(", "#define TRI_STRIP_BEGIN(", "#define TRI_BEGIN()"):
        body = fx.split(macro, 1)[1].split("\n\n", 1)[0]
        assert "V2TC_FORGET(); \\" in body, macro
        # before the header goes in the FIFO
        assert body.index("V2TC_FORGET") < body.index("SET(*tPackPtr++")
    # nothing in C builds a packet-3 header by hand except the header code itself
    # (fifo.c only decodes one, in its debug dump)
    hand = set()
    for p in sorted(SRC.glob("*.c")):
        t = p.read_text(errors="replace")
        if re.search(r"<<\s*SSTCP_PKT3_(NUMVERTEX|SMODE)_SHIFT", t):
            hand.add(p.name)
    assert hand == {"gglide.c"}, hand


@pytest.mark.parametrize("fn,file,after", [
    ("GR_ENTRY(grBufferClear,", "gglide.c", "GR_BEGIN_NOFIFOCHECK"),
    ("GR_ENTRY(grBufferSwap,", "gglide.c", None),
    ("GR_ENTRY(grGlideShutdown,", "gglide.c", None),
    ("GR_DDFUNC(_grRebuildDataList,", "gglide.c", None),
    ("GR_ENTRY(grSstWinOpen,", "gsst.c", "_GlideRoot.windowsInit = FXTRUE;"),
    ("GR_ENTRY(grSstWinClose,", "gsst.c", None),
])
def test_state_changes_forget_the_slots(fn, file, after):
    t = src(file)
    assert fn in t, fn
    body = t.split(fn, 1)[1]
    body = body[:body.index("\n}")]
    assert "V2TC_FORGET();" in body, fn
    if after:
        assert body.index(after) < body.index("V2TC_FORGET();"), fn


# ---- the RET trap --------------------------------------------------------------

def test_compare_routine_returns_with_a_plain_ret():
    x = src("xos.inc")
    # `%macro ret 0` expands to the enclosing proc's `RET %2` (xos.inc: %define %$ret RET %2)
    assert re.search(r"^%macro\s+ret\s+0", x, re.M), "xos.inc's ret macro gone? then this test needs a look"
    assert re.search(r"%define\s+%\$ret\s+RET %2", x)
    body = [code(l) for l in block(inc(), ".__tcCmpVtx:", "%ENDIF ; GLIDE_TRI_CONT")]
    rets = [l for l in body if re.match(r"ret\b", l, re.I)]
    assert rets and all(l == "RET" for l in rets), rets


def _objdump():
    od = shutil.which("i686-w64-mingw32-objdump")
    if not od:
        pytest.skip("mingw objdump absent - built continuation NOT checked")
    return od


def test_built_compare_routine_returns_one_word_not_twelve():
    dll = OUT / "glide2x_v2_tc.dll.full"
    if not dll.is_file():
        pytest.skip("glide2x_v2_tc.dll.full absent - run voodoo-cleanroom/voodoo2/build-v2.sh")
    if OUT_WHY:
        pytest.skip(OUT_WHY)
    asm = subprocess.run([_objdump(), "-d", str(dll)], capture_output=True, text=True).stdout
    outs = re.findall(r"<(_trisetup\w*@12)\.__tcCmpOut>:\n\s*[0-9a-f]+:\s+([0-9a-f ]+?)\s+\t(.*)", asm)
    assert len(outs) == 6, outs        # cull/nocull x norgb/rgb/argb
    for proc, raw, ins in outs:
        assert raw.strip() == "c3" and ins.strip() == "ret", (proc, raw, ins)
    assert not re.search(r"__tcCmp\w*>:(?:\n[^\n<]*)*?ret\s+\$0xc", asm)


def test_default_build_carries_no_continuation():
    od = _objdump()
    plain, tc = OUT / "glide2x_v2.dll.full", OUT / "glide2x_v2_tc.dll.full"
    if not plain.is_file() or not tc.is_file():
        pytest.skip("Voodoo 2 DLLs not built - run voodoo-cleanroom/voodoo2/build-v2.sh")
    if OUT_WHY:
        pytest.skip(OUT_WHY)
    sym = lambda p: subprocess.run([od, "-t", str(p)], capture_output=True, text=True).stdout
    assert not re.search(r"v2tc|__tc", sym(plain))
    assert re.search(r"\b_v2tc_gc\b", sym(tc))
