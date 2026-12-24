#!/usr/bin/env python3
"""nvxref.py - the GL_NV_register_combiners call sequences of DOOM 3's NV10
back end, read from the retail executable (1.3 or 1.3.1). READ ONLY.

Clean-room lane (voodoo-cleanroom): DOOM 3 NV10 design
docs/research/doom3-v5/impl-nv10-design.md, step S0a and Appendix B (and its
1.3.1 addendum).

The builds (KNOWN_EXES, by md5)
  1.3 (the library's DOOM3.exe until 2026-12-23; no copy is left) and 1.3.1
  (the library's since then). Any other md5 is refused before the PE is parsed
  (--any-md5 overrides). For a known build the analysis must also find exactly
  the addresses its table entry holds, or the tool refuses. The two builds
  issue the same calls (2026-12-23), so the fixture written from 1.3 stays
  1.3's file: --check compares the calls alone (check_fixture), with the
  fixture's own exe block, which must name a known build.

What it does
  The exe is opened read-only where it lies (the share by default) and is never
  copied. It is parsed in memory and disassembled; the only file this tool ever
  writes is the --json fixture you name. The fixture holds enum ARGUMENTS ONLY:
  no code bytes, no addresses, no strings from the exe. Addresses go to the
  listing on stdout, for the evidence log.

Method (Appendix B; the steps marked + were added when the scratch script was
rewritten for review):
  1. The seven entry-point pointers. For each name string: the one push of its
     address, then the NEXT call (the resolver), then the first
     `mov dword ptr [X], eax` after that call. The call has to come first: the
     compiler pushes the next name before it stores the previous result, so
     "the first store after the push" shifts the mapping by one
     (find_pointer_globals(buggy_first_store=True) reproduces that mistake for
     the tests).
  2. + The interaction function, found two independent ways that must agree:
     (a) the list function, which brackets direct calls with
         glEnable / glDisable(GL_REGISTER_COMBINERS_NV), called through the
         game's own pointers to opengl32's glEnable / glDisable;
     (b) the push of the interaction log string (the string that holds
         "RB_RenderInteraction"), which must be an instruction of (a)'s callee.
  3. + Recursive descent from the callee's entry, inside the function's
     region: from its entry up to the next address that some `call rel32` in
     .text calls (MSVC lays a function out in one piece). Conditional and direct
     jumps inside the region are followed. A direct jump out of the region is a
     tail call and is not followed (the interaction function ends in one, to a
     function that is only ever jumped to); a conditional jump out of it, or an
     instruction outside it, stops the tool. ret, int3, hlt and ud2 end a path;
     an indirect jump stops the tool (no jump tables are supported).
  4. Every `call dword ptr [G]` through the seven pointers, with its arguments
     recovered by walking BACK through the control-flow predecessors. The
     compiler shares a push across the branches of P3/P5's vertex-colour switch,
     so a walk in address order (recover_args(linear=True), kept for the tests)
     cannot recover those calls. A value argument must be an immediate push or a
     register loaded with a constant on every path; a pointer argument may be
     anything and is recorded as "<ptr>". Any other stack effect before all the
     arguments are found stops the tool.
  5. + Passes start at each CombinerParameteriNV(NUM_GENERAL_COMBINERS_NV, n).
     Exactly five, labelled in code order as Appendix B lists them
     (A, P1, P2, P4, P3/P5); the test checks each against design section 2, so a
     wrong label cannot pass silently. Calls on mutually exclusive branches are
     grouped as "alternatives"; a call inside a loop whose header lies inside
     its pass carries "loop": true.

Exit codes: 0 done (and --check matched), 1 --check differed, 2 refused (an
md5 that is not a known build's, a known build whose addresses are not its
table's, a file that is not a PE, a missing library, or an analysis rule
broke). Nothing is guessed: every rule that does not hold stops the tool with
the reason.

Needs pefile and capstone (both were in the user site-packages on the dev host:
pefile 2024.8.26, capstone 5.0.7).
"""

import argparse
import hashlib
import json
import os
import struct
import sys

DEFAULT_EXE = '/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe'

# The DOOM3.exe builds this tool knows, by md5. analyse() takes either. For a
# known build the analysis must find exactly these addresses: equal calls alone
# could hide a method that found another function.
#   1.3: design Appendix B (the pointer globals, the anchor, the list function,
#        the pass ranges, C1's loop call) and the S0a listing for the rest
#        (vcr-kmd/evidence/perf_1222/icdnv10/s0abc/nvxref_listing.log); measured
#        2026-12-22. No copy of this exe is left, so they cannot be re-measured.
#   1.3.1: measured 2026-12-23 by this tool (--any-md5, before this table had
#        the build) on the library's exe in place; design Appendix B, the 1.3.1
#        addendum.
# 'function' is (entry, end, tail calls); 'const0' is A's
# CombinerParameterfvNV(CONSTANT_COLOR0) call and its static vector;
# 'alternatives' are P3/P5's three B inputs; 'loop_calls' is C1's call.
KNOWN_EXES = {
    '7cd77c22b38c223ef1047083e374875a': {
        'version': '1.3', 'file': 'DOOM3.exe', 'size': 5832704,
        'staged': "the library's DOOM3.exe until 2026-12-23",
        'addresses': {
            'pointers': {
                'CombinerParameterfvNV': 0x138b3c0, 'CombinerParameterivNV': 0x138b3bc,
                'CombinerParameterfNV': 0x138b3b8, 'CombinerParameteriNV': 0x138b3b4,
                'CombinerInputNV': 0x138b3b0, 'CombinerOutputNV': 0x138b3ac,
                'FinalCombinerInputNV': 0x138b3a8},
            'resolver': 0x50bcf0,
            'anchor': (0x765230, 0x4be4a2),
            'list': (0x4bf2d7, 0x4be440, 0x4bf2fe),
            'function': (0x4be440, 0x4bf2cc, ((0x4bf2bf, 0x4cde20),)),
            'passes': {'A': (0x4be72c, 0x4be894), 'P1': (0x4be93a, 0x4be9d9),
                       'P2': (0x4bea7b, 0x4beb06), 'P4': (0x4bec68, 0x4bee21),
                       'P3/P5': (0x4bef61, 0x4bf1da)},
            'const0': (0x4be73c, 0x138ae7c),
            'alternatives': ((0x4befb1, 0x4befe2, 0x4bf006),),
            'loop_calls': (0x4bf1da,),
        },
    },
    'aeb70394c2fb93a8d16b727c66fcaf38': {
        'version': '1.3.1', 'file': 'DOOM3.exe', 'size': 5836800,
        'staged': "the library's DOOM3.exe since 2026-12-23 (a748a8b3)",
        'addresses': {
            'pointers': {
                'CombinerParameterfvNV': 0x138c340, 'CombinerParameterivNV': 0x138c33c,
                'CombinerParameterfNV': 0x138c338, 'CombinerParameteriNV': 0x138c334,
                'CombinerInputNV': 0x138c330, 'CombinerOutputNV': 0x138c32c,
                'FinalCombinerInputNV': 0x138c328},
            'resolver': 0x50cad0,
            'anchor': (0x766390, 0x4be6a2),
            'list': (0x4bf4d7, 0x4be640, 0x4bf4fe),
            'function': (0x4be640, 0x4bf4cc, ((0x4bf4bf, 0x4ce020),)),
            'passes': {'A': (0x4be92c, 0x4bea94), 'P1': (0x4beb3a, 0x4bebd9),
                       'P2': (0x4bec7b, 0x4bed06), 'P4': (0x4bee68, 0x4bf021),
                       'P3/P5': (0x4bf161, 0x4bf3da)},
            'const0': (0x4be93c, 0x138bdfc),
            'alternatives': ((0x4bf1b1, 0x4bf1e2, 0x4bf206),),
            'loop_calls': (0x4bf3da,),
        },
    },
}
KNOWN = 'known'      # analyse(expect_md5=KNOWN): any build in KNOWN_EXES

SCHEMA = 'nvxref/1'

REGISTER_COMBINERS_NV = 0x8522
NUM_GENERAL_COMBINERS_NV = 0x854E

# (name string in the exe, our name, stdcall argument kinds, first argument first)
ENTRY_POINTS = (
    ('glCombinerParameterfvNV', 'CombinerParameterfvNV', ('pname', 'ptr')),
    ('glCombinerParameterivNV', 'CombinerParameterivNV', ('pname', 'ptr')),
    ('glCombinerParameterfNV', 'CombinerParameterfNV', ('pname', 'float')),
    ('glCombinerParameteriNV', 'CombinerParameteriNV', ('pname', 'int')),
    ('glCombinerInputNV', 'CombinerInputNV',
     ('stage', 'portion', 'variable', 'reg_in', 'mapping', 'usage')),
    ('glCombinerOutputNV', 'CombinerOutputNV',
     ('stage', 'portion', 'reg_out', 'reg_out', 'reg_out', 'scale', 'bias',
      'bool', 'bool', 'bool')),
    ('glFinalCombinerInputNV', 'FinalCombinerInputNV',
     ('fvariable', 'freg_in', 'mapping', 'usage')),
)
KINDS = {ours: kinds for _, ours, kinds in ENTRY_POINTS}

# Enum names per argument kind (values: the extension's token list, Appendix A)
_REG_IN = {0x0000: 'GL_ZERO', 0x852A: 'GL_CONSTANT_COLOR0_NV',
           0x852B: 'GL_CONSTANT_COLOR1_NV', 0x0B60: 'GL_FOG',
           0x852C: 'GL_PRIMARY_COLOR_NV', 0x852D: 'GL_SECONDARY_COLOR_NV',
           0x852E: 'GL_SPARE0_NV', 0x852F: 'GL_SPARE1_NV'}
_REG_IN.update({0x84C0 + i: 'GL_TEXTURE%d_ARB' % i for i in range(4)})
_FREG_IN = dict(_REG_IN)
_FREG_IN.update({0x8531: 'GL_E_TIMES_F_NV',
                 0x8532: 'GL_SPARE0_PLUS_SECONDARY_COLOR_NV'})
_REG_OUT = {0x8530: 'GL_DISCARD_NV', 0x852C: 'GL_PRIMARY_COLOR_NV',
            0x852D: 'GL_SECONDARY_COLOR_NV', 0x852E: 'GL_SPARE0_NV',
            0x852F: 'GL_SPARE1_NV'}
_REG_OUT.update({0x84C0 + i: 'GL_TEXTURE%d_ARB' % i for i in range(4)})
ENUMS = {
    'pname': {0x852A: 'GL_CONSTANT_COLOR0_NV', 0x852B: 'GL_CONSTANT_COLOR1_NV',
              0x854E: 'GL_NUM_GENERAL_COMBINERS_NV',
              0x854F: 'GL_COLOR_SUM_CLAMP_NV'},
    'stage': {0x8550 + i: 'GL_COMBINER%d_NV' % i for i in range(8)},
    'portion': {0x1907: 'GL_RGB', 0x1906: 'GL_ALPHA'},
    'variable': {0x8523 + i: 'GL_VARIABLE_%s_NV' % c for i, c in enumerate('ABCD')},
    'fvariable': {0x8523 + i: 'GL_VARIABLE_%s_NV' % c for i, c in enumerate('ABCDEFG')},
    'reg_in': _REG_IN,
    'freg_in': _FREG_IN,
    'reg_out': _REG_OUT,
    'mapping': {0x8536: 'GL_UNSIGNED_IDENTITY_NV', 0x8537: 'GL_UNSIGNED_INVERT_NV',
                0x8538: 'GL_EXPAND_NORMAL_NV', 0x8539: 'GL_EXPAND_NEGATE_NV',
                0x853A: 'GL_HALF_BIAS_NORMAL_NV', 0x853B: 'GL_HALF_BIAS_NEGATE_NV',
                0x853C: 'GL_SIGNED_IDENTITY_NV', 0x853D: 'GL_SIGNED_NEGATE_NV'},
    'usage': {0x1907: 'GL_RGB', 0x1906: 'GL_ALPHA', 0x1905: 'GL_BLUE'},
    'scale': {0x0000: 'GL_NONE', 0x853E: 'GL_SCALE_BY_TWO_NV',
              0x853F: 'GL_SCALE_BY_FOUR_NV', 0x8540: 'GL_SCALE_BY_ONE_HALF_NV'},
    'bias': {0x0000: 'GL_NONE', 0x8541: 'GL_BIAS_BY_NEGATIVE_ONE_HALF_NV'},
    'bool': {0: 'GL_FALSE', 1: 'GL_TRUE'},
}

# Appendix B lists the five sequences in code order with these names
PASS_LABELS = ('A', 'P1', 'P2', 'P4', 'P3/P5')

# the anchor: an identifier inside the interaction log string (not the string)
ANCHOR = b'RB_RenderInteraction'


class NvxrefError(Exception):
    """A rule of the method did not hold: the tool refuses rather than guess."""


def _capstone():
    try:
        import capstone
        from capstone import x86_const
    except ImportError as e:   # pragma: no cover - environment
        raise NvxrefError('capstone is not importable (%s); it was in the user '
                          'site-packages on the dev host' % e)
    return capstone, x86_const


def find_all(data, pat):
    """Every offset of pat in data (overlapping)."""
    out, i = [], data.find(pat)
    while i >= 0:
        out.append(i)
        i = data.find(pat, i + 1)
    return out


def call_targets(code, base):
    """Targets of every `call rel32` (E8) byte pattern in the code that lands
    inside it. A byte pattern, not a decode: a spurious target inside a
    function would end its region early, which loses calls and fails loudly
    (five passes, and the live test pins the region)."""
    out = set()
    end = base + len(code)
    for off in find_all(code, b'\xE8'):
        if off + 5 > len(code):
            break
        t = base + off + 5 + struct.unpack_from('<i', code, off + 1)[0]
        if base <= t < end:
            out.add(t)
    return out


class Decoder:
    """Single-instruction decoding of one code buffer, cached."""

    def __init__(self, code, base):
        cs, X = _capstone()
        self.cs, self.X = cs, X
        self.md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_32)
        self.md.detail = True
        self.code, self.base, self.end = code, base, base + len(code)
        self._cache = {}
        x = X
        self._full = {}
        for full, parts in ((x.X86_REG_EAX, (x.X86_REG_EAX, x.X86_REG_AX, x.X86_REG_AH, x.X86_REG_AL)),
                            (x.X86_REG_EBX, (x.X86_REG_EBX, x.X86_REG_BX, x.X86_REG_BH, x.X86_REG_BL)),
                            (x.X86_REG_ECX, (x.X86_REG_ECX, x.X86_REG_CX, x.X86_REG_CH, x.X86_REG_CL)),
                            (x.X86_REG_EDX, (x.X86_REG_EDX, x.X86_REG_DX, x.X86_REG_DH, x.X86_REG_DL)),
                            (x.X86_REG_ESI, (x.X86_REG_ESI, x.X86_REG_SI)),
                            (x.X86_REG_EDI, (x.X86_REG_EDI, x.X86_REG_DI)),
                            (x.X86_REG_EBP, (x.X86_REG_EBP, x.X86_REG_BP)),
                            (x.X86_REG_ESP, (x.X86_REG_ESP, x.X86_REG_SP))):
            for p in parts:
                self._full[p] = full

    def at(self, addr):
        ins = self._cache.get(addr)
        if ins is None:
            if not (self.base <= addr < self.end):
                raise NvxrefError('address %#x is outside the code (%#x-%#x)'
                                  % (addr, self.base, self.end))
            off = addr - self.base
            ins = next(self.md.disasm(self.code[off:off + 16], addr, 1), None)
            if ins is None:
                raise NvxrefError('no valid instruction at %#x' % addr)
            self._cache[addr] = ins
        return ins

    def text(self, ins):
        return '%s %s' % (ins.mnemonic, ins.op_str)

    def flow(self, ins):
        """seq | call | jcc | jmp | ijmp | ret | stop"""
        X = self.X
        i = ins.id
        if i in (X.X86_INS_RET, X.X86_INS_RETF):
            return 'ret'
        if i in (X.X86_INS_INT3, X.X86_INS_HLT, X.X86_INS_UD2):
            return 'stop'
        if i == X.X86_INS_JMP:
            return 'jmp' if ins.operands[0].type == X.X86_OP_IMM else 'ijmp'
        if ins.group(self.cs.CS_GRP_JUMP):
            return 'jcc' if ins.operands[0].type == X.X86_OP_IMM else 'ijmp'
        if i == X.X86_INS_CALL:
            return 'call'
        return 'seq'

    def full_reg(self, r):
        return self._full.get(r, r)

    def writes_reg(self, ins, reg):
        _, written = ins.regs_access()
        return any(self.full_reg(w) == reg for w in written)

    def abs_mem(self, op):
        """The absolute address of a [disp32] memory operand, else None."""
        X = self.X
        if op.type != X.X86_OP_MEM:
            return None
        if op.mem.base != 0 or op.mem.index != 0:
            return None
        return op.mem.disp & 0xFFFFFFFF

    def is_call_through(self, ins, globals_):
        X = self.X
        if ins.id != X.X86_INS_CALL or len(ins.operands) != 1:
            return None
        g = self.abs_mem(ins.operands[0])
        return g if g in globals_ else None

    def stack_effect(self, ins):
        """True if ins changes ESP or writes memory through ESP (push excluded:
        the caller handles pushes)."""
        X = self.X
        if self.writes_reg(ins, X.X86_REG_ESP):
            return True
        for op in ins.operands:
            if (op.type == X.X86_OP_MEM and op.access & self.cs.CS_AC_WRITE
                    and self.full_reg(op.mem.base) == X.X86_REG_ESP):
                return True
        return False


class Cfg:
    """Recursive descent over one function."""

    def __init__(self, dec, entry, call_tgts):
        self.dec, self.entry = dec, entry
        later = [t for t in call_tgts if t > entry]
        self.limit = min(later) if later else dec.end
        self.insns, self.succ, self.pred = {}, {}, {}
        self.tail_calls, self.back_edges = [], []
        inside = lambda t: entry <= t < self.limit
        work = [entry]
        while work:
            a = work.pop()
            if a in self.insns:
                continue
            if not inside(a):
                raise NvxrefError('the walk left the function at %#x (region %#x-%#x)'
                                  % (a, entry, self.limit))
            ins = dec.at(a)
            self.insns[a] = ins
            f = dec.flow(ins)
            nxt = a + ins.size
            if f in ('seq', 'call'):
                s = [nxt]
            elif f == 'jcc':
                t = ins.operands[0].imm & 0xFFFFFFFF
                if not inside(t):
                    raise NvxrefError('conditional jump out of the function at %#x (%s)'
                                      % (a, dec.text(ins)))
                s = [t, nxt]
            elif f == 'jmp':
                t = ins.operands[0].imm & 0xFFFFFFFF
                if not inside(t):
                    self.tail_calls.append((a, t))
                    s = []
                else:
                    s = [t]
            elif f == 'ijmp':
                raise NvxrefError('indirect jump at %#x (%s): jump tables are not '
                                  'supported' % (a, dec.text(ins)))
            else:
                s = []
            s = list(dict.fromkeys(s))
            self.succ[a] = s
            for t in s:
                self.pred.setdefault(t, []).append(a)
                if t <= a:
                    self.back_edges.append((a, t))
                work.append(t)
        # no two decoded instructions may overlap
        prev_end, prev = None, None
        for a in sorted(self.insns):
            if prev_end is not None and a < prev_end:
                raise NvxrefError('instructions overlap at %#x and %#x' % (prev, a))
            prev_end, prev = a + self.insns[a].size, a
        self.lo = min(self.insns)
        self.hi = max(self.insns)
        self.hi_end = self.hi + self.insns[self.hi].size
        self._fwd = {}
        self._ends = None

    def forward_reach(self, a):
        """Addresses reachable from a over edges that go up in address (back
        edges removed), a included."""
        r = self._fwd.get(a)
        if r is None:
            r, work = set(), [a]
            while work:
                x = work.pop()
                if x in r:
                    continue
                r.add(x)
                work.extend(t for t in self.succ.get(x, ()) if t > x)
            self._fwd[a] = r
        return r

    def preds_of(self, a, linear=False):
        """The control-flow predecessors of the instruction at a; with
        linear=True, the decoded instruction that ends at a (address order)."""
        if not linear:
            return self.pred.get(a, [])
        if self._ends is None:
            self._ends = {p + i.size: p for p, i in self.insns.items()}
        p = self._ends.get(a)
        return [] if p is None else [p]


# --- argument recovery ----------------------------------------------------

def _reg_value(cfg, at, reg, linear=False):
    """('imm', v) if reg holds the constant v just before the instruction at
    `at` on every path back, else ('var', why). A backward search for the
    definitions of reg that reach `at` (one visit per instruction)."""
    dec, X = cfg.dec, cfg.dec.X
    found = set()
    stack, visited = [at], {at}
    while stack:
        a = stack.pop()
        preds = cfg.preds_of(a, linear)
        if not preds:
            found.add(('var', 'no definition before the function entry'))
            continue
        for p in preds:
            if p in visited:
                continue
            visited.add(p)
            ins = cfg.insns[p]
            if (dec.flow(ins) == 'call'
                    and reg in (X.X86_REG_EAX, X.X86_REG_ECX, X.X86_REG_EDX)):
                found.add(('var', 'clobbered by the call at %#x' % p))
                continue
            if not dec.writes_reg(ins, reg):
                stack.append(p)
                continue
            ops = ins.operands
            if (ins.id == X.X86_INS_MOV and len(ops) == 2 and ops[0].type == X.X86_OP_REG
                    and ops[0].reg == reg and ops[1].type == X.X86_OP_IMM):
                found.add(('imm', ops[1].imm & 0xFFFFFFFF))
            elif (ins.id in (X.X86_INS_XOR, X.X86_INS_SUB) and len(ops) == 2
                  and ops[0].type == X.X86_OP_REG and ops[1].type == X.X86_OP_REG
                  and ops[0].reg == reg and ops[1].reg == reg):
                found.add(('imm', 0))
            else:
                found.add(('var', '%s at %#x' % (dec.text(ins), p)))
    if len(found) == 1:
        return next(iter(found))
    return ('var', 'differs by path: %s' % sorted(found))


def recover_args(cfg, call_addr, kinds, linear=False, budget=20000):
    """The stdcall arguments of the call at call_addr, first argument first, as
    a tuple of (raw value, or None for a pointer; source text). The walk
    follows control-flow predecessors; with linear=True it takes the previous
    instruction in address order instead (the scratch method, which cannot see
    a push shared by several branches). Every path must give the same values."""
    dec, X = cfg.dec, cfg.dec.X
    n = len(kinds)
    results = set()
    stack, visited = [(call_addr, ())], set()
    while stack:
        a, got = stack.pop()
        if len(got) == n:
            results.add(got)
            continue
        if (a, got) in visited:
            continue
        visited.add((a, got))
        if len(visited) > budget:
            raise NvxrefError('call at %#x: more than %d walk states' % (call_addr, budget))
        preds = cfg.preds_of(a, linear)
        if not preds:
            raise NvxrefError('call at %#x: reached the function entry with %d of %d '
                              'arguments' % (call_addr, len(got), n))
        for p in preds:
            ins = cfg.insns[p]
            if ins.id == X.X86_INS_PUSH:
                kind = kinds[len(got)]
                op = ins.operands[0]
                if op.type == X.X86_OP_IMM:
                    v = op.imm & 0xFFFFFFFF
                    item = (None, 'imm %#x' % v) if kind == 'ptr' else (v, 'imm')
                elif op.type == X.X86_OP_REG:
                    r = dec.full_reg(op.reg)
                    val = _reg_value(cfg, p, r, linear)
                    rn = ins.reg_name(op.reg)
                    if kind == 'ptr':
                        item = (None, 'reg %s (%s)' % (rn, val[1] if val[0] == 'var'
                                                       else '%#x' % val[1]))
                    elif val[0] == 'imm':
                        item = (val[1], 'reg %s = %#x' % (rn, val[1]))
                    else:
                        raise NvxrefError('call at %#x: argument %d (%s) is pushed from %s, '
                                          'which is not a constant: %s'
                                          % (call_addr, len(got) + 1, kind, rn, val[1]))
                else:
                    if kind != 'ptr':
                        raise NvxrefError('call at %#x: argument %d (%s) is pushed from '
                                          'memory (%s)' % (call_addr, len(got) + 1, kind,
                                                           dec.text(ins)))
                    item = (None, 'mem %s' % ins.op_str)
                stack.append((p, got + (item,)))
            elif dec.flow(ins) == 'call' or dec.stack_effect(ins):
                raise NvxrefError('call at %#x: walked into "%s" at %#x with %d of %d '
                                  'arguments' % (call_addr, dec.text(ins), p, len(got), n))
            else:
                stack.append((p, got))
    values = {tuple(v for v, _ in r) for r in results}
    if len(values) != 1:
        raise NvxrefError('call at %#x: the paths disagree: %s' % (call_addr, sorted(values)))
    return sorted(results, key=repr)[0]


def name_args(fn, raw):
    """Enum names for one call's raw argument values."""
    out = []
    for kind, v in zip(KINDS[fn], raw):
        if kind == 'ptr':
            out.append('<ptr>')
        elif kind == 'int':
            out.append(struct.unpack('<i', struct.pack('<I', v))[0])
        elif kind == 'float':
            out.append(struct.unpack('<f', struct.pack('<I', v))[0])
        else:
            name = ENUMS[kind].get(v)
            if name is None:
                raise NvxrefError('%s: %#x is not a %s enum' % (fn, v, kind))
            out.append(name)
    return out


# --- the pointer globals ----------------------------------------------------

def find_pointer_globals(dec, name_va, buggy_first_store=False):
    """{our name: (global, resolver, push address)} from {our name: string VA}.
    buggy_first_store=True drops the "call first" rule: the first
    `mov [X], eax` after the push (the shifted mapping Appendix B warns of)."""
    X = dec.X
    out = {}
    code, base = dec.code, dec.base
    for ours, va in name_va.items():
        pushes = [base + o for o in find_all(code, b'\x68' + struct.pack('<I', va))]
        pushes = [a for a in pushes if dec.at(a).id == X.X86_INS_PUSH]
        if len(pushes) != 1:
            raise NvxrefError('%s: its name is pushed %d times, expected once'
                              % (ours, len(pushes)))
        a = pushes[0] + dec.at(pushes[0]).size
        resolver, store = None, None
        for _ in range(64):
            ins = dec.at(a)
            if ins.id == X.X86_INS_CALL and resolver is None and not buggy_first_store:
                op = ins.operands[0]
                resolver = (op.imm & 0xFFFFFFFF) if op.type == X.X86_OP_IMM else -1
            elif (ins.id == X.X86_INS_MOV and (resolver is not None or buggy_first_store)
                  and len(ins.operands) == 2
                  and dec.abs_mem(ins.operands[0]) is not None
                  and ins.operands[1].type == X.X86_OP_REG
                  and ins.operands[1].reg == X.X86_REG_EAX):
                store = dec.abs_mem(ins.operands[0])
                break
            a += ins.size
        if store is None:
            raise NvxrefError('%s: no store of the resolved pointer within 64 '
                              'instructions of its push' % ours)
        out[ours] = (store, resolver, pushes[0])
    if not buggy_first_store:
        if len({g for g, _, _ in out.values()}) != len(out):
            raise NvxrefError('two entry points map to one pointer: %s' % out)
        if len({r for _, r, _ in out.values()}) != 1:
            raise NvxrefError('the entry points use different resolvers: %s' % out)
    return out


# --- the PE ---------------------------------------------------------------

def file_md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _known_list():
    return ', '.join('DOOM 3 %s %s' % (k['version'], m) for m, k in KNOWN_EXES.items())


def check_md5(path, expect_md5=KNOWN):
    """(md5, size, its KNOWN_EXES entry or None), read before the PE is parsed.
    expect_md5: KNOWN (any known build), one md5 (that exe only), or None (any
    exe, --any-md5). A refusal raises NvxrefError."""
    md5, size = file_md5(path), os.path.getsize(path)
    known = KNOWN_EXES.get(md5)
    if expect_md5 == KNOWN:
        if known is None:
            raise NvxrefError('%s has md5 %s, which is not a DOOM3.exe this tool knows '
                              '(%s); refusing before the PE is parsed (--any-md5 '
                              'overrides)' % (path, md5, _known_list()))
    elif expect_md5 is not None and md5 != expect_md5:
        want = KNOWN_EXES.get(expect_md5)
        raise NvxrefError('%s has md5 %s, not the expected %s%s%s; refusing (--any-md5 '
                          'overrides)' % (path, md5, expect_md5,
                                          ' (DOOM 3 %s)' % want['version'] if want else '',
                                          '; the file is DOOM 3 %s\'s' % known['version']
                                          if known else ''))
    if known is not None and size != known['size']:
        raise NvxrefError('%s has DOOM 3 %s\'s md5 but %d bytes, not %d; refusing'
                          % (path, known['version'], size, known['size']))
    return md5, size, known


class Exe:
    """The retail exe, opened read-only in place."""

    def __init__(self, path):
        try:
            import pefile
        except ImportError as e:   # pragma: no cover - environment
            raise NvxrefError('pefile is not importable (%s)' % e)
        self.path = path
        self.md5 = file_md5(path)
        self.size = os.path.getsize(path)
        # pefile maps the named file read-only (mmap ACCESS_READ); no copy
        try:
            self.pe = pefile.PE(path, fast_load=True)
        except pefile.PEFormatError as e:
            raise NvxrefError('%s is not a PE file (%s)' % (path, e))
        self.pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        text = [s for s in self.pe.sections
                if s.Name.rstrip(b'\0') == b'.text' and s.Characteristics & 0x20000000]
        if len(text) != 1:
            raise NvxrefError('expected one executable .text section, found %d' % len(text))
        t = text[0]
        n = min(t.Misc_VirtualSize, t.SizeOfRawData)
        self.text_va = self.base + t.VirtualAddress
        self.code = bytes(t.get_data()[:n])
        self.data_secs = [(self.base + s.VirtualAddress, bytes(s.get_data()))
                          for s in self.pe.sections if not s.Characteristics & 0x20000000]

    def close(self):
        self.pe.close()

    def find_cstring(self, name):
        """The VA of the NUL-terminated string `name` (not a tail of a longer
        identifier) in the non-executable sections; it must occur once."""
        hits = []
        pat = name.encode('ascii') + b'\0'
        for va, data in self.data_secs:
            for off in find_all(data, pat):
                before = data[off - 1:off] if off else b'\0'
                if not (before.isalnum() or before == b'_'):
                    hits.append(va + off)
        if len(hits) != 1:
            raise NvxrefError('string %r occurs %d times, expected once' % (name, len(hits)))
        return hits[0]

    def strings_containing(self, needle):
        """VAs of the starts of the NUL-terminated strings that contain needle."""
        out = set()
        for va, data in self.data_secs:
            for off in find_all(data, needle):
                start = data.rfind(b'\0', 0, off) + 1
                out.add(va + start)
        return sorted(out)

    def iat(self, dll, func):
        for e in getattr(self.pe, 'DIRECTORY_ENTRY_IMPORT', []):
            if e.dll.decode('ascii', 'replace').lower() != dll.lower():
                continue
            for imp in e.imports:
                if imp.name and imp.name.decode('ascii', 'replace') == func:
                    return imp.address
        raise NvxrefError('%s!%s is not imported' % (dll, func))


def pointers_loaded_from(dec, slot):
    """Globals that receive the value of the IAT slot: `mov reg, [slot]`
    followed (before reg changes or control leaves) by `mov [G], reg`."""
    X = dec.X
    out = set()
    for off in find_all(dec.code, struct.pack('<I', slot)):
        for back in (1, 2):
            a = dec.base + off - back
            try:
                ins = dec.at(a)
            except NvxrefError:
                continue
            if (ins.id != X.X86_INS_MOV or ins.size != back + 4
                    or ins.operands[0].type != X.X86_OP_REG
                    or dec.abs_mem(ins.operands[1]) != slot):
                continue
            reg = dec.full_reg(ins.operands[0].reg)
            b = a + ins.size
            for _ in range(8):
                nx = dec.at(b)
                if (nx.id == X.X86_INS_MOV and len(nx.operands) == 2
                        and dec.abs_mem(nx.operands[0]) is not None
                        and nx.operands[1].type == X.X86_OP_REG
                        and dec.full_reg(nx.operands[1].reg) == reg):
                    out.add(dec.abs_mem(nx.operands[0]))
                elif dec.writes_reg(nx, reg) or dec.flow(nx) != 'seq':
                    break
                b += nx.size
    return out


def find_list_functions(dec, enable_ptrs, disable_ptrs):
    """Every `push REGISTER_COMBINERS_NV; call [glEnable pointer]` site with
    the direct calls made before the matching disable: [(enable, [callees],
    disable)]. A straight-line scan of at most 64 instructions."""
    X = dec.X
    out = []
    for off in find_all(dec.code, b'\x68' + struct.pack('<I', REGISTER_COMBINERS_NV)):
        a = dec.base + off
        ins = dec.at(a)
        if ins.id != X.X86_INS_PUSH:
            continue
        nxt = dec.at(a + ins.size)
        if dec.is_call_through(nxt, enable_ptrs) is None:
            continue
        b = nxt.address + nxt.size
        callees, disable = [], None
        for _ in range(64):
            i2 = dec.at(b)
            if (i2.id == X.X86_INS_PUSH and i2.operands[0].type == X.X86_OP_IMM
                    and i2.operands[0].imm == REGISTER_COMBINERS_NV):
                i3 = dec.at(b + i2.size)
                if dec.is_call_through(i3, disable_ptrs) is not None:
                    disable = b
                    break
            if i2.id == X.X86_INS_CALL and i2.operands[0].type == X.X86_OP_IMM:
                callees.append(i2.operands[0].imm & 0xFFFFFFFF)
            if dec.flow(i2) == 'ret':
                break
            b += i2.size
        out.append((a, callees, disable))
    return out


# --- the analysis -----------------------------------------------------------

def group_pass(cfg, calls, start):
    """Group one pass's calls (sorted [(addr, fn, raw, sources)]): mutually
    exclusive calls into alternatives, and mark calls inside a loop whose
    header lies inside the pass."""
    addrs = [c[0] for c in calls]
    excl = {a: set() for a in addrs}
    for i, a in enumerate(addrs):
        for b in addrs[i + 1:]:
            if b not in cfg.forward_reach(a):
                excl[a].add(b)
                excl[b].add(a)
    loops = set()
    for src, tgt in cfg.back_edges:
        if tgt < start:
            continue
        body = cfg.forward_reach(tgt)
        for a in addrs:
            if tgt <= a <= src and a in body and src in cfg.forward_reach(a):
                loops.add(a)
    entries, i = [], 0
    while i < len(calls):
        a = addrs[i]
        if not excl[a]:
            entries.append([calls[i]])
            i += 1
            continue
        group = {a} | excl[a]
        for g in group:
            if (group - {g}) != excl[g]:
                raise NvxrefError('the alternatives at %#x are not one exclusive group'
                                  % a)
        members = [c for c in calls if c[0] in group]
        if addrs[i:i + len(members)] != [c[0] for c in members]:
            raise NvxrefError('the alternatives at %#x are not consecutive' % a)
        entries.append(members)
        i += len(members)
    return entries, loops


def _hex(x):
    """A table value with its addresses in hex, for a refusal's text."""
    if isinstance(x, bool) or x is None:
        return repr(x)
    if isinstance(x, int):
        return '%#x' % x
    if isinstance(x, dict):
        return '{%s}' % ', '.join('%s: %s' % (k, _hex(v)) for k, v in sorted(x.items()))
    if isinstance(x, (tuple, list)):
        return '(%s)' % ', '.join(_hex(v) for v in x)
    return repr(x)


def found_addresses(res):
    """An analysis's addresses, in the shape of a KNOWN_EXES 'addresses' entry."""
    f = res['function']
    rs = sorted({r for _, r, _ in res['pointers'].values()})
    const0 = None
    for p in res['passes']:
        if p['label'] != 'A':
            continue
        fv = [c for e in p['entries'] for c in e if c[1] == 'CombinerParameterfvNV']
        if fv:
            src = fv[0][3][1]
            const0 = (fv[0][0], int(src[4:], 16) if src.startswith('imm 0x') else src)
    return {
        'pointers': {k: v[0] for k, v in res['pointers'].items()},
        'resolver': rs[0] if len(rs) == 1 else tuple(rs),
        'anchor': (res['anchor']['string'], res['anchor']['push']),
        'list': tuple(res['list']),
        'function': (f['entry'], f['end'], tuple(tuple(t) for t in f['tail_calls'])),
        'passes': {p['label']: (p['lo'], p['hi']) for p in res['passes']},
        'const0': const0,
        'alternatives': tuple(tuple(c[0] for c in e) for p in res['passes']
                              for e in p['entries'] if len(e) > 1),
        'loop_calls': tuple(sorted(a for p in res['passes'] for a in p['loops'])),
    }


def check_addresses(res, known):
    """Refuse an analysis of a known build whose addresses are not its table's."""
    want, got = known['addresses'], found_addresses(res)
    bad = [k for k in sorted(set(want) | set(got)) if want.get(k) != got.get(k)]
    if bad:
        raise NvxrefError('%s is DOOM 3 %s by its md5, but the analysis found other '
                          'addresses than KNOWN_EXES holds for that build: %s; refusing'
                          % (res['path'], known['version'],
                             '; '.join('%s found %s, the table has %s'
                                       % (k, _hex(got.get(k)), _hex(want.get(k)))
                                       for k in bad)))


def analyse(path=DEFAULT_EXE, expect_md5=KNOWN):
    """Everything the listing and the fixture need, as a dict. expect_md5 as
    check_md5 takes it: the md5 is checked before the PE is parsed, and a
    known build's addresses after the analysis."""
    md5, _, known = check_md5(path, expect_md5)
    exe = Exe(path)
    try:
        if exe.md5 != md5:
            raise NvxrefError('%s changed while it was read (md5 %s, then %s); refusing'
                              % (path, md5, exe.md5))
        dec = Decoder(exe.code, exe.text_va)
        name_va = {ours: exe.find_cstring(s) for s, ours, _ in ENTRY_POINTS}
        ptrs = find_pointer_globals(dec, name_va)
        g2fn = {g: ours for ours, (g, _, _) in ptrs.items()}

        en_slot = exe.iat('OPENGL32.dll', 'glEnable')
        dis_slot = exe.iat('OPENGL32.dll', 'glDisable')
        en_ptrs = pointers_loaded_from(dec, en_slot)
        dis_ptrs = pointers_loaded_from(dec, dis_slot)
        if not en_ptrs or not dis_ptrs:
            raise NvxrefError('no pointer receives glEnable / glDisable')
        tgts = call_targets(exe.code, exe.text_va)

        anchor_strs = exe.strings_containing(ANCHOR)
        anchor_pushes = []
        for sva in anchor_strs:
            for off in find_all(exe.code, b'\x68' + struct.pack('<I', sva)):
                if dec.at(exe.text_va + off).id == dec.X.X86_INS_PUSH:
                    anchor_pushes.append((exe.text_va + off, sva))

        lists = find_list_functions(dec, en_ptrs, dis_ptrs)
        matches, skipped = [], []
        for en, callees, dis in lists:
            for c in sorted(set(callees)):
                try:
                    cfg = Cfg(dec, c, tgts)
                except NvxrefError as e:
                    # a callee we cannot analyse cannot be the one we want;
                    # if it was, "found 0" below refuses
                    skipped.append((c, str(e)))
                    continue
                inside = [(p, s) for p, s in anchor_pushes if p in cfg.insns]
                if inside:
                    matches.append((en, c, dis, cfg, inside))
        if len(matches) != 1:
            raise NvxrefError('expected one list function whose callee pushes the '
                              'interaction log string, found %d' % len(matches))
        en, entry, dis, cfg, inside = matches[0]
        if dis is None:
            raise NvxrefError('the list function at %#x has no matching disable' % en)
        if len(inside) != 1:
            raise NvxrefError('the interaction function pushes %d anchor strings'
                              % len(inside))
        anchor_push, anchor_va = inside[0]

        calls = []
        for a in sorted(cfg.insns):
            g = dec.is_call_through(cfg.insns[a], g2fn)
            if g is None:
                continue
            fn = g2fn[g]
            args = recover_args(cfg, a, KINDS[fn])
            raw = tuple(v for v, _ in args)
            calls.append((a, fn, raw, tuple(s for _, s in args)))

        starts = [i for i, c in enumerate(calls)
                  if c[1] == 'CombinerParameteriNV' and c[2][0] == NUM_GENERAL_COMBINERS_NV]
        if not starts or starts[0] != 0:
            raise NvxrefError('a combiner call comes before the first '
                              'NUM_GENERAL_COMBINERS_NV')
        if len(starts) != len(PASS_LABELS):
            raise NvxrefError('expected %d passes (NUM_GENERAL_COMBINERS_NV calls), '
                              'found %d' % (len(PASS_LABELS), len(starts)))
        passes = []
        for k, s in enumerate(starts):
            e = starts[k + 1] if k + 1 < len(starts) else len(calls)
            pc = calls[s:e]
            for c in pc[1:]:
                if c[0] not in cfg.forward_reach(pc[0][0]):
                    raise NvxrefError('call at %#x is not reached from its pass start '
                                      '%#x' % (c[0], pc[0][0]))
            entries, loops = group_pass(cfg, pc, pc[0][0])
            passes.append({'label': PASS_LABELS[k], 'lo': pc[0][0], 'hi': pc[-1][0],
                           'entries': entries, 'loops': loops})

        res = {
            'path': path, 'md5': exe.md5, 'size': exe.size, 'base': exe.base,
            'version': known['version'] if known else None,
            'text': (exe.text_va, exe.text_va + len(exe.code)),
            'pointers': ptrs, 'name_va': name_va,
            'iat': {'glEnable': en_slot, 'glDisable': dis_slot},
            'enable_ptrs': sorted(en_ptrs), 'disable_ptrs': sorted(dis_ptrs),
            'list_sites': [(a, sorted(set(c)), d) for a, c, d in lists],
            'skipped_callees': skipped,
            'list': (en, entry, dis),
            'anchor': {'strings': anchor_strs, 'pushes': anchor_pushes,
                       'push': anchor_push, 'string': anchor_va},
            'function': {'entry': cfg.entry, 'lo': cfg.lo, 'end': cfg.hi_end,
                         'limit': cfg.limit,
                         'insns': len(cfg.insns), 'tail_calls': cfg.tail_calls,
                         'back_edges': sorted(cfg.back_edges)},
            'calls': calls, 'passes': passes,
        }
        if known is not None:
            check_addresses(res, known)
        return res
    finally:
        exe.close()


def _call_obj(c, loops):
    o = {'fn': c[1], 'args': name_args(c[1], c[2])}
    if c[0] in loops:
        o['loop'] = True
    return o


def _what(version):
    return ('GL_NV_register_combiners calls of DOOM 3 %s (NV10 back end), read '
            'from the retail exe by voodoo-cleanroom/tools/nvxref.py: enum '
            'arguments only, first argument first, passes in code order'
            % (version or '(an exe this tool does not know)'))


def fixture(res, as_exe=None):
    """The commit-ready fixture: enum arguments only. as_exe, a KNOWN_EXES md5,
    puts that build's provenance ('what' and 'exe') in place of the analysed
    exe's, so that a comparison judges the calls alone."""
    passes = []
    for p in res['passes']:
        calls = []
        for e in p['entries']:
            if len(e) == 1:
                calls.append(_call_obj(e[0], p['loops']))
            else:
                calls.append({'alternatives': [_call_obj(c, p['loops']) for c in e]})
        passes.append({'label': p['label'], 'calls': calls})
    if as_exe is None:
        version = res.get('version')
        exe = {'file': os.path.basename(res['path']), 'md5': res['md5'],
               'size': res['size']}
    else:
        k = KNOWN_EXES.get(as_exe)
        if k is None:
            raise NvxrefError('%s is not the md5 of a build in KNOWN_EXES' % as_exe)
        version = k['version']
        exe = {'file': k['file'], 'md5': as_exe, 'size': k['size']}
    return {
        'schema': SCHEMA,
        'what': _what(version),
        'exe': exe,
        'list': {'enable': 'GL_REGISTER_COMBINERS_NV',
                 'loop_calls': 'the interaction function',
                 'disable': 'GL_REGISTER_COMBINERS_NV'},
        'passes': passes,
    }


def fixture_text(res, as_exe=None):
    """The fixture as JSON text, one call per line so a diff reads per call."""
    fx = fixture(res, as_exe)
    one = lambda o: json.dumps(o, separators=(', ', ': '))
    out = ['{']
    for k in ('schema', 'what', 'exe', 'list'):
        out.append(' %s: %s,' % (json.dumps(k), one(fx[k])))
    out.append(' "passes": [')
    for i, p in enumerate(fx['passes']):
        out.append('  {"label": %s, "calls": [' % json.dumps(p['label']))
        for j, c in enumerate(p['calls']):
            tail = ',' if j + 1 < len(p['calls']) else ''
            if 'alternatives' in c:
                out.append('   {"alternatives": [')
                for m, a in enumerate(c['alternatives']):
                    out.append('    %s%s' % (one(a), ',' if m + 1 < len(c['alternatives']) else ''))
                out.append('   ]}%s' % tail)
            else:
                out.append('   %s%s' % (one(c), tail))
        out.append('  ]}%s' % (',' if i + 1 < len(fx['passes']) else ''))
    out.append(' ]')
    out.append('}')
    text = '\n'.join(out) + '\n'
    if json.loads(text) != fx:      # the layout must not change the content
        raise NvxrefError('fixture_text does not round-trip')
    return text


def check_fixture(res, text):
    """'' if the fixture text holds the calls the analysis read, whichever known
    build each came from; else why not. The fixture's exe block must be a
    KNOWN_EXES build's (file, md5 and size as the table has them); the analysis
    is rendered with that block and compared byte for byte."""
    try:
        fx = json.loads(text)
    except ValueError as e:
        return 'the fixture is not JSON (%s)' % e
    ex = fx.get('exe') if isinstance(fx, dict) else None
    k = KNOWN_EXES.get(ex.get('md5')) if isinstance(ex, dict) else None
    if k is None:
        return 'the fixture names an exe this tool does not know: %r' % (ex,)
    if ex != {'file': k['file'], 'md5': ex['md5'], 'size': k['size']}:
        return ("the fixture's exe block %r is not DOOM 3 %s's as KNOWN_EXES has it"
                % (ex, k['version']))
    want = fixture_text(res, as_exe=ex['md5']).split('\n')
    have = text.split('\n')
    if want != have:
        diff = [i + 1 for i, (x, y) in enumerate(zip(want, have)) if x != y]
        if len(want) != len(have):
            diff.append('length %d, not %d lines' % (len(have), len(want)))
        return ('it differs from the analysis (read as DOOM 3 %s\'s file) at line(s) %s'
                % (k['version'], ', '.join(str(d) for d in diff[:8])))
    return ''


def listing(res):
    L = []
    w = L.append
    w('nvxref: %s' % res['path'])
    w('  size %d  md5 %s' % (res['size'], res['md5']))
    v = res.get('version')
    w('  build: %s' % ('DOOM 3 %s (KNOWN_EXES: %s); the addresses below are its table '
                       'entry\'s' % (v, KNOWN_EXES[res['md5']]['staged']) if v else
                       'NOT one this tool knows (--any-md5): its addresses were checked '
                       'against no table'))
    w('  image base %#x  .text %#x-%#x' % (res['base'], *res['text']))
    w('entry-point pointers (name string, its push, resolver, store):')
    for _, ours, _ in ENTRY_POINTS:
        g, r, p = res['pointers'][ours]
        w('  %-23s name@%#x  push@%#x  call %#x  -> [%#x]'
          % (ours, res['name_va'][ours], p, r, g))
    w('opengl32 glEnable IAT %#x -> pointers %s; glDisable IAT %#x -> pointers %s'
      % (res['iat']['glEnable'], ', '.join('%#x' % x for x in res['enable_ptrs']),
         res['iat']['glDisable'], ', '.join('%#x' % x for x in res['disable_ptrs'])))
    w('enable(REGISTER_COMBINERS_NV) sites: %s' % '; '.join(
        '%#x (direct calls %s, disable %s)' % (a, ', '.join('%#x' % x for x in c) or '-',
                                              '%#x' % d if d else '-')
        for a, c, d in res['list_sites']))
    for c, why in res['skipped_callees']:
        w('  callee %#x not analysed: %s' % (c, why))
    en, entry, dis = res['list']
    w('list function: enable at %#x, calls %#x, disable at %#x' % (en, entry, dis))
    an = res['anchor']
    w('anchor: %d string(s) hold "RB_RenderInteraction" (%s); pushes at %s; the one '
      'inside the function: string %#x pushed at %#x'
      % (len(an['strings']), ', '.join('%#x' % s for s in an['strings']),
         ', '.join('%#x' % p for p, _ in an['pushes']), an['string'], an['push']))
    f = res['function']
    w('interaction function: entry %#x, %d instructions, %#x-%#x (region up to the '
      'next call target, %#x)' % (f['entry'], f['insns'], f['lo'], f['end'], f['limit']))
    w('  tail calls: %s' % (', '.join('%#x -> %#x' % t for t in f['tail_calls']) or '-'))
    w('  back edges: %s' % (', '.join('%#x -> %#x' % t for t in f['back_edges']) or '-'))
    for p in res['passes']:
        w('pass %s: %#x-%#x' % (p['label'], p['lo'], p['hi']))
        for e in p['entries']:
            for j, c in enumerate(e):
                tag = ''
                if len(e) > 1:
                    tag += '  [alternative %d of %d]' % (j + 1, len(e))
                if c[0] in p['loops']:
                    tag += '  [in a loop]'
                ptrs = ['%s' % s for s, k in zip(c[3], KINDS[c[1]]) if k == 'ptr']
                if ptrs:
                    tag += '  [pointer: %s]' % '; '.join(ptrs)
                w('  %#x %s(%s)%s' % (c[0], c[1],
                                      ', '.join(str(a) for a in name_args(c[1], c[2])), tag))
    return '\n'.join(L) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('exe', nargs='?', default=DEFAULT_EXE,
                    help='the retail exe (default: the share\'s, read in place)')
    ap.add_argument('--json', metavar='PATH', help='write the fixture here')
    ap.add_argument('--check', metavar='PATH',
                    help='compare with this fixture; exit 1 if it differs')
    ap.add_argument('--any-md5', action='store_true',
                    help='analyse an exe whose md5 is not a known build\'s (1.3, 1.3.1)')
    a = ap.parse_args(argv)
    try:
        res = analyse(a.exe, None if a.any_md5 else KNOWN)
    except (NvxrefError, OSError) as e:
        print('nvxref: REFUSED: %s' % e, file=sys.stderr)
        return 2
    sys.stdout.write(listing(res))
    text = fixture_text(res)
    if a.json:
        with open(a.json, 'w') as f:
            f.write(text)
        print('fixture written: %s' % a.json)
    if a.check:
        with open(a.check) as f:
            old = f.read()
        why = check_fixture(res, old)
        if why:
            print('nvxref: the exe does NOT match the fixture %s: %s' % (a.check, why),
                  file=sys.stderr)
            return 1
        print('fixture matches: %s (the same calls; the fixture was read from DOOM 3 %s, '
              'this exe is %s)' % (a.check, KNOWN_EXES[json.loads(old)['exe']['md5']]['version'],
                                   'DOOM 3 %s' % res['version'] if res['version']
                                   else 'not a known build'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
