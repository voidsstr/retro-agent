#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""p5model.py - a Pentium (P5/P54C) timing model over an instruction trace.
Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.

Used by pktcost.py p5. The input is what pkttime.exe's trace mode writes (tools/pkttime): the
EIP of every instruction mglx's emitter executed, single-stepped under a debugger, call by
call, plus an index of what each call was; and the disassembly of the same exe
(i686-w64-mingw32-objdump -d -M intel --insn-width=16). The model replays each call's
instructions in order on an in-order, two-pipe P5:

- pairing: U+V when both are simple (MOV, ALU, INC/DEC, LEA, PUSH/POP reg, TEST; shifts by a
  constant and ADC/SBB in U only; near JMP/CALL/Jcc in V only), the second neither reads nor
  writes a register the first writes (flags into a Jcc, ESP between PUSH/POP excepted), no
  prefix but 0F on a Jcc, no displacement together with an immediate. x87 instructions go to
  U alone; an FXCH after a pairable one (FLD, FADD/FSUB/FMUL/FDIV, FCOM, FCHS, FABS) is free.
- clocks (the Intel P5 tables): ALU r,m 2, ALU m,r and m,imm 3, MOVZX/MOVSX 3, IMUL 9, MUL 10,
  DIV 41, shift by CL 4, CALL/JMP indirect 2, RET 2, LEAVE 3, CDQ 2, SETcc 2, NEG/NOT 1 (NP),
  a prefix 1; FLD 1, FILD 1 (result in 3), FADD/FSUB 1 (result in 3), FMUL 1 (result in 3, the
  next FMUL 2 after), FDIV 1 issued then 19 (PC24: mglx and pkttime set it) during which
  integer work goes on and other x87 waits, FST/FSTP m 2 (the value one clock earlier),
  FIST/FISTP 6, FNSTSW 6, FLDCW 8, FCHS/FABS 1.
- AGI: an address register written the clock before costs 1 (not ESP after PUSH/POP/CALL/RET).
- branches: a 2-bit counter per branch in an unbounded BTB, a branch not in it predicted not
  taken, an indirect jump/call and a RET predicted to their last target (the P54C has no
  return stack); a miss costs 3 clocks in U, 4 in V.
- memory: every load and store hits L1 (pkttime keeps the FIFO lines in the cache, and its
  minimum over repeats is the warm figure); bank conflicts are ignored. The FIFO's bus is
  modelled separately (fifo_stores below) as two write buffers draining one word each per
  `drain` clocks: a FIFO store that finds both full waits.

What it is not: not timed (the RDTSC figures are pkttime's), not the P55C (no MMX pairing
rules), no cache or TLB misses, no misaligned access, no prefetch-queue or decode stalls.
Every number that comes out of it is labelled "trace" by pktcost.py.
"""
import re
import struct
from collections import defaultdict

LINE_RE = re.compile(r"^\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s*\t(.*)$")
FUNC_RE = re.compile(r"^([0-9a-f]+) <(.+)>:$")
REG32 = {"eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp"}
ALIAS = {"al": "eax", "ah": "eax", "ax": "eax", "bl": "ebx", "bh": "ebx", "bx": "ebx",
         "cl": "ecx", "ch": "ecx", "cx": "ecx", "dl": "edx", "dh": "edx", "dx": "edx",
         "si": "esi", "di": "edi", "bp": "ebp", "sp": "esp"}
PREFIX_BYTES = {0x66, 0x67, 0xF2, 0xF3, 0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0xF0}
ALU = {"add", "sub", "and", "or", "xor", "cmp", "test"}
SHIFT = {"shl", "shr", "sar", "sal", "rol", "ror"}
JCC = {"jo", "jno", "jb", "jae", "je", "jne", "jbe", "ja", "js", "jns", "jp", "jnp", "jl",
       "jge", "jle", "jg", "jc", "jnc", "jz", "jnz", "jnae", "jnb", "jna", "jnbe", "jpe", "jpo",
       "jnge", "jnl", "jng", "jnle", "jecxz"}
# x87: (U-pipe clocks, result latency, pushes, pops, FXCH may pair after it)
FP_ARITH = {"fadd", "fsub", "fsubr", "fmul", "fdiv", "fdivr", "faddp", "fsubp", "fsubrp",
            "fmulp", "fdivp", "fdivrp", "fiadd", "fisub", "fimul", "fidiv"}
FDIV_CLOCKS = 19        # PC24


def reg_of(tok):
    t = tok.strip().lower()
    return t if t in REG32 else ALIAS.get(t)


def split_ops(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


class Ins:
    __slots__ = ("addr", "size", "func", "text", "mn", "ops", "pair", "dur", "reads", "writes",
                 "areg", "fp", "br", "nprefix", "store", "load", "esp_impl", "rep", "base")

    def __repr__(self):
        return "%x %s %s" % (self.addr, self.func, self.text)


def decode(addr, raw, text, func):
    """one instruction's P5 attributes from its bytes and its Intel-syntax text"""
    i = Ins()
    i.addr, i.size, i.func, i.text = addr, len(raw), func, text
    toks = text.split(None, 1)
    words = []
    rest = text
    i.rep = False
    while toks and toks[0] in ("rep", "repz", "repnz", "repe", "repne", "lock", "data16", "addr16",
                               "ds", "es", "ss", "cs", "fs", "gs"):
        if toks[0].startswith("rep"):
            i.rep = True
        words.append(toks[0])
        rest = toks[1] if len(toks) > 1 else ""
        toks = rest.split(None, 1)
    i.mn = toks[0] if toks else "?"
    opstr = toks[1].split("#")[0].strip() if len(toks) > 1 else ""
    i.ops = split_ops(opstr)
    k = 0
    while k < len(raw) and raw[k] in PREFIX_BYTES:
        k += 1
    i.nprefix = k
    escape0f = k < len(raw) and raw[k] == 0x0F
    mn = i.mn
    i.reads, i.writes, i.areg = set(), set(), set()
    i.fp = None
    i.br = None
    i.store = i.load = False
    i.esp_impl = False
    i.base = None
    mem = [o for o in i.ops if "[" in o or "ds:" in o]
    for o in mem:
        inner = o[o.find("[") + 1:o.rfind("]")] if "[" in o else ""
        for t in re.split(r"[+\-*]", inner):
            r = reg_of(t)
            if r:
                i.areg.add(r)
        m = re.match(r"\s*([a-z]+)", inner)
        if m and reg_of(m.group(1)):
            i.base = reg_of(m.group(1))
    has_disp = any(re.search(r"(0x[0-9a-f]+|ds:)", o) for o in mem)
    imm = any(re.fullmatch(r"-?(0x[0-9a-f]+|\d+)", o) for o in i.ops)
    regs = [reg_of(o) for o in i.ops]
    dst_mem = bool(i.ops) and ("[" in i.ops[0] or "ds:" in i.ops[0])
    src_mem = len(i.ops) > 1 and ("[" in i.ops[1] or "ds:" in i.ops[1])
    pair, dur = "NP", 1
    if mn.startswith("f") and mn not in ("fs", "gs"):
        return decode_fp(i, mn, mem, dst_mem)
    if mn == "mov":
        pair, dur = "UV", 1
        if regs[0]:
            i.writes.add(regs[0])
        if len(regs) > 1 and regs[1]:
            i.reads.add(regs[1])
        i.store, i.load = dst_mem, src_mem
    elif mn in ALU or mn in ("adc", "sbb"):
        pair = "UV" if mn in ALU else "U"
        dur = 3 if dst_mem and mn not in ("cmp", "test") else 2 if (dst_mem or src_mem) else 1
        for r in regs:
            if r:
                i.reads.add(r)
        if regs[0] and mn not in ("cmp", "test"):
            i.writes.add(regs[0])
        if mn in ("xor", "sub") and len(regs) > 1 and regs[0] and regs[0] == regs[1]:
            i.reads.discard(regs[0])
        i.store = dst_mem and mn not in ("cmp", "test")
        i.load = dst_mem or src_mem
    elif mn in ("inc", "dec"):
        pair, dur = "UV", (3 if dst_mem else 1)
        if regs[0]:
            i.reads.add(regs[0])
            i.writes.add(regs[0])
        i.store = i.load = dst_mem
    elif mn == "lea":
        pair, dur = "UV", 1
        i.writes.add(regs[0])
    elif mn in ("nop", "xchg") and (mn == "nop" or i.ops == ["ax", "ax"]):
        pair, dur = "UV", 1
    elif mn == "push":
        i.esp_impl = True
        pair, dur = ("NP", 2) if dst_mem else ("UV", 1)
        if regs[0]:
            i.reads.add(regs[0])
        i.reads.add("esp")
        i.writes.add("esp")
        i.load = dst_mem
        i.store = True
    elif mn == "pop":
        i.esp_impl = True
        pair, dur = ("NP", 3) if dst_mem else ("UV", 1)
        if regs[0]:
            i.writes.add(regs[0])
        i.reads.add("esp")
        i.writes.add("esp")
        i.load = True
    elif mn in SHIFT:
        bycl = len(i.ops) > 1 and i.ops[1] == "cl"
        pair, dur = ("NP", 4) if bycl else ("U", 3 if dst_mem else 1)
        if regs[0]:
            i.reads.add(regs[0])
            i.writes.add(regs[0])
        if bycl:
            i.reads.add("ecx")
        i.store = i.load = dst_mem
    elif mn in ("neg", "not"):
        pair, dur = "NP", (3 if dst_mem else 1)
        if regs[0]:
            i.reads.add(regs[0])
            i.writes.add(regs[0])
        i.store = i.load = dst_mem
    elif mn in ("movzx", "movsx"):
        pair, dur = "NP", 3
        i.writes.add(regs[0])
        if regs[1]:
            i.reads.add(regs[1])
        i.load = src_mem
    elif mn == "imul":
        pair, dur = "NP", 9
        i.writes.add(regs[0] if len(i.ops) > 1 else "edx")
        for r in regs[1:]:
            if r:
                i.reads.add(r)
        if len(i.ops) == 1:
            i.reads.add("eax")
            i.writes.add("eax")
        elif len(i.ops) == 2:
            i.reads.add(regs[0])
        i.load = any("[" in o for o in i.ops)
    elif mn in ("mul", "div", "idiv"):
        pair, dur = "NP", {"mul": 10, "div": 41, "idiv": 46}[mn]
        i.reads |= {"eax", "edx"} | ({regs[0]} if regs[0] else set())
        i.writes |= {"eax", "edx"}
        i.load = dst_mem
    elif mn in ("cdq", "cltd"):
        pair, dur = "NP", 2
        i.reads.add("eax")
        i.writes.add("edx")
    elif mn in ("cwde", "cwtl"):
        pair, dur = "NP", 3
        i.reads.add("eax")
        i.writes.add("eax")
    elif mn.startswith("set"):
        pair, dur = "NP", 2
        if regs[0]:
            i.writes.add(regs[0])
        i.store = dst_mem
    elif mn == "xchg":
        pair, dur = "NP", (3 if mem else 2)
        for r in regs:
            if r:
                i.reads.add(r)
                i.writes.add(r)
    elif mn == "leave":
        pair, dur = "NP", 3
        i.reads |= {"ebp"}
        i.writes |= {"esp", "ebp"}
        i.esp_impl = True
    elif mn == "call":
        i.esp_impl = True
        i.reads.add("esp")
        i.writes.add("esp")
        i.store = True
        if re.fullmatch(r"[0-9a-f]+ <.*>|0x[0-9a-f]+|[0-9a-f]+", opstr):
            pair, dur, i.br = "V", 1, "call"
        else:
            pair, dur, i.br = "NP", 2, "calli"
            for r in regs:
                if r:
                    i.reads.add(r)
            i.load = bool(mem)
    elif mn == "ret":
        i.esp_impl = True
        pair, dur, i.br = "NP", (3 if i.ops else 2), "ret"
        i.reads.add("esp")
        i.writes.add("esp")
        i.load = True
    elif mn == "jmp":
        if re.fullmatch(r"[0-9a-f]+ <.*>|0x[0-9a-f]+|[0-9a-f]+", opstr):
            pair, dur, i.br = "V", 1, "jmp"
        else:
            pair, dur, i.br = "NP", 2, "jmpi"
            for r in regs:
                if r:
                    i.reads.add(r)
            i.load = bool(mem)
    elif mn in JCC:
        pair, dur, i.br = "V", 1, "jcc"
        if mn == "jecxz":
            i.reads.add("ecx")
    elif mn in ("movs", "movsd", "movsb", "movsw", "stos", "stosd", "stosb", "stosw", "lods",
                "lodsd", "lodsb"):
        pair, dur = "NP", (13 if i.rep else 4)
        i.reads |= {"esi", "edi", "ecx", "eax"}
        i.writes |= {"esi", "edi", "ecx", "eax"}
        i.store = "movs" in mn or "stos" in mn
        i.load = "movs" in mn or "lods" in mn
    elif mn in ("cld", "std"):
        pair, dur = "NP", 2
    elif mn in ("sahf", "lahf"):
        pair, dur = "NP", 2
        i.reads.add("eax")
        i.writes.add("eax")
    elif mn == "bswap":
        pair, dur = "NP", 1
        i.reads.add(regs[0])
        i.writes.add(regs[0])
    elif mn == "int3":
        pair, dur = "NP", 0
    else:
        pair, dur = "NP", 2
        for r in regs:
            if r:
                i.reads.add(r)
                i.writes.add(r)
    if (escape0f and i.br != "jcc") or (has_disp and imm) or i.nprefix:
        pair = "NP"
    i.pair, i.dur = pair, dur + i.nprefix
    return i


def decode_fp(i, mn, mem, dst_mem):
    """x87: fp = (kind, U clocks, latency, pushes, pops, stack slots read, FXCH may follow)"""
    ops = i.ops
    st = []
    for o in ops:                     # the stack operands in operand order (destination first)
        m = re.fullmatch(r"st\((\d)\)", o)
        if m:
            st.append(int(m.group(1)))
        elif o == "st":
            st.append(0)
    i.pair = "U"
    i.load = bool(mem) and not mn.startswith(("fst", "fist", "fnst"))
    i.store = bool(mem) and mn.startswith(("fst", "fist", "fnst"))
    if mn == "fnstsw" and ops and reg_of(ops[0]):
        i.writes.add("eax")
    base = mn
    pops = 1 if mn.endswith("p") and mn not in ("fcomp", "fucomp", "fcompp", "fucompp") else 0
    if mn in ("fcomp", "fucomp", "ficomp"):
        pops = 1
    if mn in ("fcompp", "fucompp"):
        pops = 2
    if mn in ("fld", "fild", "fldz", "fld1", "fldpi", "fldl2e", "fldln2", "fldlg2", "fldl2t"):
        src = [s for s in st] if mn == "fld" and not mem else []
        lat = 3 if mn == "fild" else (2 if mn in ("fldz", "fld1") else 1)
        i.fp = ("load", 2 if mn in ("fldz", "fld1") else 1, lat, 1, 0, src, True)
    elif mn in ("fst", "fstp", "fist", "fistp"):
        u = 6 if mn.startswith("fist") else (2 if mem else 1)
        reads = [0]
        i.fp = ("store", u, 0, 0, pops, reads, False)
        if not mem:
            i.fp = ("move", 1, 1, 0, pops, [0], False) + (st[0] if st else 1,)
    elif mn == "fxch":
        i.fp = ("fxch", 1, 0, 0, 0, [], False, st[0] if st else 1)
    elif mn in FP_ARITH:
        lat = FDIV_CLOCKS if "div" in mn else 3
        if mem:
            reads, dst = [0], 0
        elif len(st) == 2:
            reads, dst = [st[0], st[1]], st[0]
        elif len(st) == 1:
            reads, dst = [0, st[0]], 0
        else:
            reads, dst = [0, 1], 1
        kind = "div" if "div" in mn else ("mul" if "mul" in mn else "add")
        i.fp = (kind, 1 if not mn.startswith("fi") else 4, lat, 0, pops, reads, True, dst)
    elif mn in ("fchs", "fabs"):
        i.fp = ("unary", 1, 1, 0, 0, [0], True, 0)
    elif mn in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp", "ficom", "ficomp", "ftst"):
        reads = [0] + (st[:1] if st else ([1] if not mem and mn not in ("ftst",) else []))
        i.fp = ("cmp", 1, 1, 0, pops, reads, True)
    elif mn in ("fnstsw", "fstsw"):
        i.fp = ("stsw", 6, 0, 0, 0, [], False)
    elif mn == "fldcw":
        i.fp = ("ctl", 8, 0, 0, 0, [], False)
    elif mn in ("fnstcw", "fstcw"):
        i.fp = ("ctl", 2, 0, 0, 0, [], False)
    elif mn == "fsqrt":
        i.fp = ("div", 1, 70, 0, 0, [0], False, 0)
    elif mn == "frndint":
        i.fp = ("unary", 12, 12, 0, 0, [0], False, 0)
    elif mn in ("fwait", "wait"):
        i.fp = ("ctl", 1, 0, 0, 0, [], False)
    elif mn in ("ffree", "fninit", "finit", "fincstp", "fdecstp"):
        i.fp = ("ctl", 2, 0, 0, 0, [], False)
    else:
        i.fp = ("other", 3, 3, 0, 0, [0], False, 0)
    i.dur = i.fp[1]
    i.pair = "U"
    return i


def load_disasm(text):
    """{address: Ins} from objdump -d -M intel --insn-width=16"""
    ins = {}
    func = "?"
    for line in text.splitlines():
        m = FUNC_RE.match(line)
        if m:
            func = m.group(2)
            continue
        m = LINE_RE.match(line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        raw = bytes(int(b, 16) for b in m.group(2).split())
        ins[addr] = decode(addr, raw, m.group(3).strip(), func)
    return ins


TR_CALL, TR_END = 0xFFFFFFFF, 0xFFFFFFFE
LONG_AGO = -100.0


def read_trace(data):
    """[(id, [eip, ...]), ...] from pkttime's trace stream"""
    a = struct.unpack("<%dI" % (len(data) // 4), data[:len(data) // 4 * 4])
    calls, k = [], 0
    while k < len(a):
        if a[k] != TR_CALL:
            k += 1
            continue
        cid, k = a[k + 1], k + 2
        start = k
        while k < len(a) and a[k] not in (TR_END, TR_CALL):
            k += 1
        calls.append((cid, a[start:k]))
        if k < len(a) and a[k] == TR_END:
            k += 1
    return calls


def read_index(data):
    """{id: dict(pass, batch, pm, ret, pkts, verts, words)} from pkttime's <trace>.idx"""
    out = {}
    for off in range(0, len(data) // 32 * 32, 32):
        cid, p, b, pm, ret, pk, v, w = struct.unpack_from("<8I", data, off)
        out[cid] = dict(id=cid, pass_=p, batch=b, pm=pm, ret=ret - (1 << 32) if ret >= 1 << 31 else ret,
                        pkts=pk, verts=v, words=w)
    return out


class Model:
    """the P5 state carried from call to call (the BTB); time restarts at 0 each call"""

    def __init__(self, ins, fifo_store=None, drain=7.56):
        """fifo_store(i) says whether store i reaches the FIFO. When it also has reset() and
        see(i), reset() runs at the start of each call and see(i) after each instruction the
        call issues, so it can follow state across instructions (pktcost.FifoStores: the x87
        bodies' drain into the SINK on the stack is not the FIFO)."""
        self.ins = ins
        self.btb = {}
        self.fifo_store = fifo_store or (lambda i: False)
        self.drain = drain
        self.unknown = 0

    def run(self, eips, skip_funcs=()):
        ins = self.ins
        see = getattr(self.fifo_store, "see", None)
        if getattr(self.fifo_store, "reset", None) is not None:
            self.fifo_store.reset()
        now = 0.0                     # the next clock the U pipe can take an instruction
        # a register this call has not written was written long before it: no AGI, no wait
        # (a default of 0 charged an AGI to the first [reg] access of every call)
        reg_ready = defaultdict(lambda: LONG_AGO)
        reg_esp_impl = {}             # ESP last written by PUSH/POP/CALL/RET: no AGI
        fst = [LONG_AGO] * 8          # x87 stack: when each slot's value is ready
        fpu_busy = 0.0                # FDIV in progress until
        last_fmul = -9.0
        prev = None                   # the last instruction issued in U, unpaired so far
        prev_t = 0.0
        wb = []                       # FIFO write buffers: when each drains
        stats = defaultdict(float)
        by_func = defaultdict(float)
        nfifo = 0
        n = len(eips)
        k = 0
        last_eip = None
        while k < n:
            eip = eips[k]
            i = ins.get(eip)
            if i is None:
                self.unknown += 1
                now += 1
                prev = None
                k += 1
                continue
            if i.func in skip_funcs or i.mn == "int3":
                k += 1
                prev = None
                continue
            if eip == last_eip and i.rep:
                now += 1           # one more iteration of a REP string instruction
                stats["rep"] += 1
                k += 1
                continue
            last_eip = eip
            now_before = now
            nxt = eips[k + 1] if k + 1 < n else None
            t0 = 0.0                  # when its operands allow it to start (not the pipe)
            # data and address dependencies
            for r in i.reads:
                if r in i.areg or (r == "esp" and i.esp_impl and reg_esp_impl.get("esp")):
                    continue          # the P5's own ESP adder for PUSH/POP/CALL/RET
                if reg_ready[r] > t0:
                    t0 = reg_ready[r]
            for r in i.areg:
                need = reg_ready[r] + (0 if (r == "esp" and reg_esp_impl.get("esp")) else 1)
                if need > t0:
                    if need > now and reg_ready[r] <= now:
                        stats["agi"] += need - now
                    t0 = need
            fp = i.fp
            if fp is not None:
                kind = fp[0]
                ready = 0.0
                for s in fp[5]:
                    ready = max(ready, fst[s] + (1 if kind == "store" else 0))
                if kind != "fxch" and fpu_busy > ready:
                    ready = fpu_busy          # no x87 instruction overlaps a divide; integer work does
                if kind == "mul":
                    ready = max(ready, last_fmul + 2)
                if ready > t0:
                    if ready > now:
                        stats["fpstall"] += ready - max(now, t0)
                    t0 = ready
            # pairing with the instruction before
            paired = False
            if prev is not None and t0 <= prev_t:
                if fp is not None and fp[0] == "fxch" and prev.fp is not None and prev.fp[6]:
                    paired = True
                elif fp is None and prev.fp is None and prev.pair in ("UV", "U") and i.pair in ("UV", "V"):
                    dep = (i.reads | i.writes | i.areg) & prev.writes
                    if prev.esp_impl and i.esp_impl:
                        dep.discard("esp")
                    paired = not dep
            if paired:
                t = prev_t
                end = t + (0 if fp is not None else i.dur)
                if end > now:
                    now = end
                prev = None
                stats["pairs"] += 1
            else:
                t = t0 if t0 > now else now
                now = t + i.dur
                prev, prev_t = i, t
            # results
            if fp is None:
                lat = i.dur if i.dur > 1 else 1
                for r in i.writes:
                    reg_ready[r] = t + lat
                    reg_esp_impl[r] = i.esp_impl
            else:
                kind = fp[0]
                if kind == "load":
                    fst = [t + fp[2]] + fst[:7]
                elif kind == "store":
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                elif kind == "move":
                    dst = fp[7]
                    fst[dst] = fst[0]
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                elif kind == "fxch":
                    s = fp[7]
                    fst[0], fst[s] = fst[s], fst[0]
                elif kind in ("add", "mul", "div", "unary", "other"):
                    dst = fp[7]
                    fst[dst] = t + fp[2]
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                    if kind == "mul":
                        last_fmul = t
                    if kind == "div":
                        fpu_busy = t + fp[2]
                elif kind == "cmp":
                    for _ in range(fp[4]):
                        fst = fst[1:] + [0.0]
                if "eax" in i.writes:
                    reg_ready["eax"] = t + i.dur
            # the FIFO's two write buffers
            if i.store and self.fifo_store(i):
                nfifo += 1
                wb = [x for x in wb if x > t]
                if len(wb) >= 2:
                    wait = min(wb) - t
                    stats["bus"] += wait
                    now += wait
                    t += wait
                    wb = [x for x in wb if x > t]
                wb.append((max(wb) if wb else t) + self.drain)
            if see is not None:
                see(i)
            # branches
            if i.br is not None and nxt is not None:
                fall = eip + i.size
                taken = nxt != fall
                e = self.btb.get(eip)
                if i.br == "jcc":
                    pred_taken = e is not None and e[0] >= 2
                    miss = pred_taken != taken or (taken and e is not None and e[1] != nxt)
                    if e is None:
                        cnt = 3               # entered when first taken, strongly taken
                    else:
                        cnt = min(3, e[0] + 1) if taken else max(0, e[0] - 1)
                    if taken or e is not None:
                        self.btb[eip] = (cnt, nxt if taken else (e[1] if e else None))
                else:
                    miss = e is None or e[1] != nxt
                    self.btb[eip] = (3, nxt)
                if miss:
                    pen = 4 if paired else 3
                    now += pen
                    stats["mispredict"] += pen
                    stats["mispredicts"] += 1
                prev = None
            by_func[i.func] += now - now_before
            stats["instructions"] += 1
            k += 1
        stats["clocks"] = now
        stats["fifo_stores"] = nfifo
        return now, stats, by_func
