"""Shared by test_g2rec.py and test_mglspy.py: build the recorder DLLs of
voodoo-cleanroom/voodoo2/tools/ (g2rec, mglspy) into a temporary directory, write the PE
harness's case header (tests/native/harness/g2rec_pe_x86.c), run a scenario, parse its report.

Nothing is written into the tree. Every scripted pointer argument points into a data pool the
harness maps at POOL_BASE and fills from a formula plus the patches this module records, so a
test can compute every md5 the log should carry from the same bytes, independently of the
recorder's own code.
"""
import hashlib
import importlib.util
import re
import shutil
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "voodoo-cleanroom" / "voodoo2" / "tools"
G2REC = TOOLS / "g2rec"
MGLSPY = TOOLS / "mglspy"
G2LIST = TOOLS / "g2shot" / "exports.txt"
GLLIST = ROOT / "voodoo-cleanroom" / "minigl" / "exports.txt"
HARNESS = ROOT / "tests" / "native" / "harness" / "g2rec_pe_x86.c"
CROSS = "i686-w64-mingw32-"
POOL_BASE = 0x30000000
POOL_SIZE = 0x40000
# tests/python/test_minigl_build.py's freestanding 32-bit flags
X86_CFLAGS = ["-m32", "-std=gnu11", "-O1", "-Wall", "-ffreestanding", "-fno-builtin", "-fno-pie",
              "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
              "-fno-tree-loop-distribute-patterns", "-mno-sse"]
CW_GAME = 0x027F       # the control word the scripts run under (53-bit precision, all masked)
TID = 0x77


def missing_tools():
    need = [CROSS + t for t in ("gcc", "as", "dlltool", "strip", "objdump")] + ["gcc", "ld"]
    return [t for t in need if not shutil.which(t)]


def gen():
    spec = importlib.util.spec_from_file_location("g2rec_gen", G2REC / "gen.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def audit_mod():
    spec = importlib.util.spec_from_file_location("g2rec_audit", G2REC / "audit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build(tool, out):
    """Runs the tool's build.sh into `out`; returns (stdout+stderr, returncode)."""
    script = (G2REC if tool == "g2rec" else MGLSPY) / "build.sh"
    r = subprocess.run(["bash", str(script), str(out)], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def md5(b):
    return hashlib.md5(bytes(b)).hexdigest()


def f32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


# ---- the PE image, read here independently of objdump ----------------------------------------
def pe_info(dll):
    """(image base, size of image, {export name: (ordinal, rva)}) of a PE32 DLL's bytes."""
    pe = struct.unpack_from("<I", dll, 0x3C)[0]
    assert dll[pe:pe + 4] == b"PE\0\0"
    nsec, optsize = struct.unpack_from("<H", dll, pe + 6)[0], struct.unpack_from("<H", dll, pe + 20)[0]
    opt = pe + 24
    assert struct.unpack_from("<H", dll, opt)[0] == 0x10B                  # PE32
    base, size = struct.unpack_from("<I", dll, opt + 28)[0], struct.unpack_from("<I", dll, opt + 56)[0]
    exp_rva = struct.unpack_from("<I", dll, opt + 96)[0]
    secs = []
    for i in range(nsec):
        o = opt + optsize + 40 * i
        vsize, va, rsize, raw = struct.unpack_from("<IIII", dll, o + 8)
        secs.append((va, max(vsize, rsize), raw))

    def off(rva):
        for va, n, raw in secs:
            if va <= rva < va + n:
                return raw + rva - va
        raise ValueError("rva %x in no section" % rva)

    def cstr(rva):
        o = off(rva)
        return dll[o:dll.index(b"\0", o)].decode("ascii")

    out = {}
    if exp_rva:
        e = off(exp_rva)
        obase, nfun, nnames, afun, anames, aord = struct.unpack_from("<IIIIII", dll, e + 16)
        funs = struct.unpack_from("<%dI" % nfun, dll, off(afun)) if nfun else ()
        for i in range(nnames):
            nm = cstr(struct.unpack_from("<I", dll, off(anames) + 4 * i)[0])
            k = struct.unpack_from("<H", dll, off(aord) + 2 * i)[0]
            out[nm] = (obase + k, funs[k])
    return base, size, out


# ---- the data pool -------------------------------------------------------------------------
class Pool:
    def __init__(self):
        i = range(POOL_SIZE)
        self.data = bytearray(((k * 131 + (k >> 8) * 7 + 3) & 255) for k in i)
        self.top = 0x100
        self.patches = []

    def alloc(self, n, align=16):
        self.top = (self.top + align - 1) & ~(align - 1)
        off = self.top
        self.top += max(n, 1)
        if self.top > POOL_SIZE:
            raise RuntimeError("the harness pool is full")
        return off

    def region(self, n, align=16):
        """n bytes of formula data; returns the address."""
        return POOL_BASE + self.alloc(n, align)

    def put(self, b, align=16, room=0):
        off = self.alloc(len(b) + room, align)
        self.data[off:off + len(b)] = b
        self.patches.append((off, bytes(b)))
        return POOL_BASE + off

    def read(self, addr, n):
        off = addr - POOL_BASE
        assert 0 <= off and off + n <= POOL_SIZE
        return bytes(self.data[off:off + n])


# ---- the call script -------------------------------------------------------------------------
PLAIN = {"i", "u", "x", "e", "ge", "b", "u8", "i8", "u16", "i16", "raw", "a", "h"}


def vertex_bytes(seed):
    return struct.pack("<15f", *[seed + 0.5 * k for k in range(15)])


def default_args(row, pool, k):
    """Distinct, safe values for every argument of one generated row: a plain value differs per
    call and per argument (so a swapped or shifted argument shows), every pointer points at its
    own pool region (so nothing a fake or a hook writes lands on data another call hashes)."""
    vals = []
    names = [a[0] for a in row.args]
    counts = set()
    for a in row.args:
        if a[1].startswith("arr:") and a[1].split(":")[2].startswith("@"):
            counts.add(names.index(a[1].split(":")[2][1:]))
    for j, (name, spec, conv) in enumerate(row.args):
        t = spec.split(":")[0]
        if j in counts or t == "c":
            vals.append(3)
        elif t == "ge":
            vals.append(0x7F00 + 0x10 * j + (k & 15))     # never a real GL enum
        elif t in PLAIN:
            vals.append(0x40000000 | ((k & 0xfff) << 12) | (j << 4) | 1)
        elif t == "f":
            vals.append(f32(1.0 + 0.25 * j + k))
        elif t == "d":
            lo, hi = struct.unpack("<II", struct.pack("<d", 2.0 + 0.125 * j + k))
            vals += [lo, hi]
        elif t == "fn":
            vals.append(0x0BADF00D)
        elif t == "s":
            vals.append(pool.put(b"str-%d-%d\0" % (k, j)))
        elif t == "v":
            vals.append(pool.put(vertex_bytes(k + j)))
        elif t == "vn":
            vals.append(pool.put(b"".join(vertex_bytes(k + 10 * v) for v in range(3))))
        elif t == "in":
            vals.append(pool.put(struct.pack("<3I", 2, 0, 1)))
        elif t == "ti":
            data = pool.region(64)
            vals.append(pool.put(struct.pack("<5I", 8, 6, 3, 0xA, data)))
        else:                                               # p, out, img, arr, pv, pfd
            vals.append(pool.region(512))
    return vals


def call(name, pop, args, cw=CW_GAME, tid=TID, flags=0):
    assert len(args) == pop // 4, (name, pop, args)
    return dict(name=name, pop=pop, flags=flags, cw=cw, tid=tid, a=list(args))


VIA_EAX, FRET, FILL_LFB = 1, 2, 4


# ---- the header ------------------------------------------------------------------------------
def c_bytes(b):
    out, chunk = [], 48
    for i in range(0, len(b), chunk):
        out.append('"' + "".join("\\x%02x" % c for c in b[i:i + chunk]) + '"')
    return "\n    ".join(out) if out else '""'


def header(dll, dll_file, nexts, scens, pool, env_block):
    """nexts: [(name, pop, returns_float[, extension])] - an extension is not found by
    GetProcAddress, only by the next's wglGetProcAddress; scens: [dict(name, env=[..], prefill, create_fails,
    crt, loadlib, reloc, missing, calls=[call(...)])]. create_fails is a bit mask: bit i makes the
    i-th CreateFileA fail with error 3."""
    L = ['#define DLL_FILE "%s"' % dll_file, "static const u8 dll_img[] = {"]
    for i in range(0, len(dll), 24):
        L.append("    " + ",".join("0x%02x" % c for c in dll[i:i + 24]) + ",")
    L += ["};", "static const u32 dll_len = sizeof dll_img;",
          "#define POOL_BASE 0x%08xu" % POOL_BASE, "#define POOL_SIZE 0x%xu" % POOL_SIZE,
          "static const struct { u32 off, len; const char *bytes; } pool_patch[] = {"]
    for off, b in pool.patches or [(0, b"")]:
        L.append("    { 0x%x, %d, %s }," % (off, len(b), c_bytes(b)))
    L += ["};", "static const char env_block[] = %s;" % c_bytes(env_block)]
    if not nexts:
        nexts = [("(none)", 0, False)]
    nexts = [tuple(x) + (False,) * (4 - len(x)) for x in nexts]     # (name, pop, float, ext)
    L.append("static const struct nx nexts[] = {")
    L += ['    { "%s", %d, %d },' % (n, p, (1 if f else 0) | (2 if e else 0)) for n, p, f, e in nexts]
    L.append("};")
    L.append("__attribute__((used)) u32 nx_fval = 0x40490fdbu;   /* pi: a next's float answer */")
    asm = ['".text\\n"']
    for i, (n, p, f, e) in enumerate(nexts):
        asm += ['"nx_%d:\\n"' % i, '"  pushl %%eax\\n"', '"  fnstcw (%%esp)\\n"',
                '"  leal 8(%%esp), %%eax\\n"', '"  pushl %%eax\\n"', '"  pushl $%d\\n"' % i,
                '"  call nx_record\\n"', '"  addl $12, %%esp\\n"', '"  movl nx_edx, %%edx\\n"']
        if f:
            asm.append('"  flds nx_fval\\n"')
        asm.append('"  ret $%d\\n"' % p if p else '"  ret\\n"')
    L.append("__asm__(" + "\n        ".join(a.replace("%%", "%") for a in asm) + ");")
    L += ["extern char nx_%d[];" % i for i in range(len(nexts))]
    L.append("static void *const nx_fn[] = { %s };" % ", ".join("nx_%d" % i for i in range(len(nexts))))
    for k, s in enumerate(scens):
        L.append("static const char *const env_%d[] = { %s0 };" % (
            k, "".join('"%s", ' % e.replace("\\", "\\\\") for e in s.get("env", []))))
        L.append("static const struct cl calls_%d[] = {" % k)
        for c in s["calls"] or [call("(none)", 0, [])]:
            L.append('    { "%s", %d, %d, 0x%xu, 0x%xu, { %s } },' % (
                c["name"], c["pop"], c["flags"], c["cw"], c["tid"],
                ", ".join("0x%xu" % (v & 0xffffffff) for v in c["a"]) or "0"))
        L.append("};")
    L.append("static const struct sc scens[] = {")
    for k, s in enumerate(scens):
        miss = s.get("missing")
        L.append('    { "%s", env_%d, %du, %d, %d, %d, %d, %s, calls_%d, %d },' % (
            s["name"], k, s.get("prefill", 0), s.get("create_fails", 0), s.get("crt", 0),
            s.get("loadlib", 0), s.get("reloc", 0), '"%s"' % miss if miss else "0", k,
            len(s["calls"])))
    L.append("};")
    return "\n".join(L) + "\n"


def compile_harness(text, work):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    (work / "g2rec_case.h").write_text(text)
    obj, exe = work / "h.o", work / "harness"
    r = subprocess.run(["gcc"] + X86_CFLAGS + ["-I", str(work), "-c", str(HARNESS), "-o", str(obj)],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("the harness does not compile:\n" + r.stderr[-4000:])
    r = subprocess.run(["ld", "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", str(obj),
                        "-o", str(exe)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("the harness does not link:\n" + r.stderr[-4000:])
    return exe


class Run:
    """One scenario's report."""

    def __init__(self, out, rc):
        self.rc, self.raw = rc, out
        pre, _, rest = out.partition("LOG-BEGIN\n")
        self.log, _, tail = rest.partition("LOG-END\n")
        self.lines = [l for l in self.log.split("\r\n")]
        if self.lines and self.lines[-1] == "":
            self.lines.pop()
        self.events, self.calls, self.nexts = [], [], []
        for line in pre.splitlines():
            kind = line.split(" ", 1)[0]
            if kind == "CALL":
                m = re.match(r"CALL (\S+(?:\(\w+\))?) popped=(\d+) eax=([0-9a-f]{8}) edx=([0-9a-f]{8}) "
                             r"regs=(\S+) cw=([0-9a-f]{4}) top=(\d)/(\d)/(\d)(?: fret=([0-9a-f]{8}))?$", line)
                assert m, line
                c = dict(name=m.group(1), popped=int(m.group(2)), eax=int(m.group(3), 16),
                         edx=int(m.group(4), 16), regs=m.group(5), cw=int(m.group(6), 16),
                         top=(int(m.group(7)), int(m.group(8)), int(m.group(9))),
                         fret=int(m.group(10), 16) if m.group(10) else None, nexts=[])
                c["nexts"] = [e for k, e in self._since_last_call()]
                self.calls.append(c)
                self.events.append(("CALL", c))
            elif kind == "NEXT":
                m = re.match(r"NEXT (\S+) cw=([0-9a-f]{4}) top=(\d) args=(.*)$", line)
                assert m, line
                n = dict(name=m.group(1), cw=int(m.group(2), 16), top=int(m.group(3)),
                         args=[int(x, 16) for x in m.group(4).split(",") if x])
                self.nexts.append(n)
                self.events.append(("NEXT", n))
            else:
                self.events.append((kind, line))
        self.bin, self.fakes, self.creates = b"", {}, []
        self.ended = False
        self.writes_bad = self.handles_open = self.file_len = None
        for line in tail.splitlines():
            if line.startswith("BIN "):
                self.bin = bytes.fromhex(line[4:])
            elif line.startswith("FAKE "):
                _, n, v = line.split(" ")
                self.fakes[n] = int(v)
            elif line.startswith("CREATE "):
                p = line.split(" ", 3)
                self.creates.append((int(p[1]), p[2], p[3]))
            elif line.startswith("WRITES-BAD "):
                self.writes_bad = int(line.split()[1])
            elif line.startswith("HANDLES-OPEN "):
                self.handles_open = int(line.split()[1])
            elif line.startswith("FILE-LEN "):
                self.file_len = int(line.split()[1])
            elif line == "END":
                self.ended = True

    def _since_last_call(self):
        out = []
        for kind, e in reversed(self.events):
            if kind == "CALL":
                break
            if kind == "NEXT":
                out.append((kind, e))
        return list(reversed(out))

    def other(self, kind):
        return [e for k, e in self.events if k == kind]

    def scripted(self):
        """The CALL results of the script itself (DllMain's attach and detach left out)."""
        return [c for c in self.calls if not c["name"].startswith("DllMain")]


def run(exe, scenario, timeout=60):
    r = subprocess.run([str(exe), scenario], capture_output=True, timeout=timeout)
    out = r.stdout.decode("latin-1")
    if r.returncode != 0 or "\nEND\n" not in out:
        raise AssertionError("harness scenario %s: exit %s\n%s\n%s" % (
            scenario, r.returncode, out[-3000:], r.stderr.decode("latin-1")[-2000:]))
    return Run(out, r.returncode)


def log_calls(lines):
    """The logged call lines (not '#', '@', '.', '!!!'), as (name, rest)."""
    out = []
    for l in lines:
        if not l or l[0] in "#@." or l.startswith("!!!"):
            continue
        n, _, rest = l.partition(" ")
        out.append((n, rest))
    return out


def after(lines, start, prefix):
    """The continuation lines that follow the first line equal to or starting with `start`.
    An '@env' dump (taken inside grGlideInit, grSstWinOpen, wglCreateContext) sits between a
    call's line and what came back, so it does not end the call's continuation lines."""
    for i, l in enumerate(lines):
        if l == start or l.startswith(start + " "):
            out = []
            for m in lines[i + 1:]:
                if m.startswith("@env "):
                    continue
                if not m.startswith("."):
                    break
                if m.startswith(prefix):
                    out.append(m)
            return out
    raise AssertionError("no log line %r" % start)
