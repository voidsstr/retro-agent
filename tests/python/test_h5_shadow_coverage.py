"""OUR h5 Glide 3 (fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow; the clean-room lane, NOT the
vintage retro-3dfx Glide): the shadow command FIFO's P1 - the coverage of its sync points (design
voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md, 9.3 "coverage").

The claim: every read or direct write of the card - an access macro (GR_GET, GR_CAGP_GET, GR_CAGP_SET, GET,
GR_SET_DIRECT, GR_SET_IO ...), a call into minihwc (hwcSLIRead*, hwcGamma*, every hwc* that is not shown below
to touch nothing), and the moment an LFB lock is granted - runs with the mirror holding nothing the card has
not seen, on every path of the C DLL's build: no FIFO writer between the drain and the access. Or it is on
ALLOW with a reason. A bare SET() (a store the packet macros are built on) is accounted for separately.

How: the TRUE fork source at the pinned commit (git archive of a clone's object store at test time; nothing of
it is copied into this repo) is preprocessed as the C DLL is built - the objects and defines of the commit's
own Makefile.mingw, mingw -E - with a marker before every use of an access macro and one at the top of the
room check (every packet starts there). h5shadow_flow.py then runs a branch-aware dataflow over every
function and asks, at every access, whether the mirror can hold unsent bytes (state D).

The model's premises are checked here too, against the same source: each condition rule (a branch on which
this context's shadow is known to be off), each minihwc call taken as harmless, and the places the model
cannot see (a register pointer read outside the macros, a bare store, a drain the code could skip, a
Makefile condition it cannot evaluate). Since the two reviews (2026-12-23) also the two premises the AA and
transport refusals rest on: gc->grPixelSample (the open's AA refusal reads it) is set only by grSstWinOpenExt
before its arm or by a surface context, and &gc->cmdTransportInfo leaves the DLL only through
_grCommandTransportInfo (grCommandTransportInfoExt2), which turns the shadow off first.

Each check is mutation-tested below (test_the_mutation_is_caught), and 094k (83a06f2, no drains) must fail.

NOT covered here, and where it is: the shadow's own engine (drain, cap, wrap, disarm, the lost context) runs
against a simulated chip in test_h5_shadowfifo.py; the switch, the knobs and the refusals in
test_h5_shadow_policy.py; the LFB pointer reads and writes inside a lock window (the window's write-through) in
test_h5_shadowfifo.py; the asm triangle setup is refused at the open (test_h5_shadow_policy.py), so only the C
build is analysed. The model (h5shadow_flow.py) does not follow return values: a function's exits are joined,
whatever it returned.

P2 (094n, SHADOW_P2, 2026-12-24): the claims, rules and premises are checked on both pins (the `shadow`
fixture's p1 and p2); P2 changes only the shadow's own files, so nothing pinned here changed, and every
mutation is caught on both.
"""
import collections
import concurrent.futures
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import fork_source_support as fss
import h5shadow_flow as F
import test_h5_shadowfifo_design as design
from h5shadow_support import SRC, SHADOW, SHADOW_P2, K094, clone_with, show

MINGW = design.MINGW
MINIHWC = "glide3x/h5/minihwc"

# the card's access macros, marked at every use (their own #define lines, and those lines' continuations, are
# not)
GLIDE_ACCESS = ("GR_GET16", "GR_GET", "GR_CAGP_GET", "GR_CAGP_SET", "GR_SLAVE_CAGP_GET", "GR_SLAVE_CAGP_SET",
                "GET16", "GET", "GR_SET_DIRECT", "GR_SET_IO")
# The LFB itself is read and written through a pointer, by the application and by grLfbRead/WriteRegion, in
# the window between a granted lock and its unlock. Those accesses carry no macro. What makes them safe is the
# lock rule (design 4.2): the window opens with nothing unsent, and inside it every packet is written through
# (that part runs on the simulated chip, test_h5_shadowfifo.py). The opening is checked here as an access of
# its own: a marker on the grant, `lfbLockCount = lockCount + 1` in _grLfbLock. (grLfbLock's forced-32bpp read
# lock grants a malloc'd copy, not the LFB: grLfbReadRegionOrigin read it through a lock of its own.)
LFB_GRANT = "        /* Increment lock count */\n        gc->cmdTransportInfo.lfbLockCount = lockCount + 1;"
# A bare SET()/SET16()/SETF() is a store to memory: the FIFO's (the packet macros are built on it), the LFB's or a
# register's. The packet macros' bodies are not marked; every bare use in CODE is (RAW_MARK), and the compiled
# ones must be on RAW_STORES with what they store into.
RAW_STORE = ("SET16", "SETF", "SET")
RAW_MARK = "__SFS_"
# minihwc's own (for the harmless check)
HWC_ACCESS = ("HWC_IO_LOAD", "HWC_IO_STORE", "HWC_IO_LOAD_SLAVE", "HWC_IO_STORE_SLAVE", "HWC_CAGP_LOAD",
              "HWC_CAGP_STORE", "HWC_WAX_LOAD", "HWC_WAX_STORE", "HWC_SST_LOAD", "HWC_SST_STORE",
              "HWC_SST_LOAD_SLAVE", "HWC_SST_STORE_SLAVE")

# Branches on which THIS context's shadow is off (state O). Each premise is checked by test_the_rules_hold.
COND_RULES = (
    (r"__builtin_expect\(_grShadowArmed!=0,0\)", False,
     "H5SF_DRAIN's own test is false: no context is armed (_grShadowArmed counts the armed ones)"),
    (r"\(?gc->windowed\)?", True, "a windowed context: the open refuses it (R_WINDOWED), and an armed one never "
                                  "becomes windowed (only the surface API's contexts are)"),
    (r"!\(?gc->windowed\)?", False, "the same, written the other way round"),
    (r"!gc->cmdTransportInfo\.autoBump", True, "bump mode: the open refuses it (R_BUMP), and an armed context's "
                                                "autoBump is never changed"),
    (r"hwcAafOn", True, "the AA filter: hwcAafEnv decides it once, before any open, and the open refuses it "
                        "(R_AAF)"),
    (r"\*gc->lostContext", True, "a lost context: every later drain discards (nothing of the mirror reaches the "
                                 "card), and 094k itself writes nothing while lost (GR_BEGIN returns)"),
    (r"!gc", True, "no context on this thread: none of its own can be armed"),
)

# minihwc calls that touch nothing on the card: checked by test_the_harmless_calls_touch_nothing
HARMLESS = {
    "hwcAafEnv": "reads the AA filter's environment once, at init",
    "hwcGetErrorString": "returns a static string",
    "hwcGetenv": "the environment, then the registry",
    "hwcIsOSWin9x": "GetVersionEx",
    "hwcResolutionSupported": "a table lookup",
    "hwcTrace": "a line to the trace file",
    "hwcTraceLevel": "reads FX_GLIDE_TRACE once",
    "hwcTraceOn": "hwcTraceLevel() > 0",
}

# What the harmless closures call outside minihwc, and from where: (outside call) -> ({minihwc callers}, why).
# The check is an equality: a new call, or a known one from a new place, fails.
_LIBC = "the C library: the trace and the map log files, the environment"
_REG = "the registry: the board's driver key (getRegPath), then the value"
HARMLESS_EXTERNAL = {
    "getenv": ({"hwcAafEnv", "hwcGetenv", "hwcLogLine", "hwcTraceLevel", "hwcTraceOpen"}, _LIBC),
    "atoi": ({"hwcTraceLevel"}, _LIBC), "sprintf": ({"hwcTraceOpen"}, _LIBC),
    "strcat": ({"getRegPath"}, _LIBC), "strlen": ({"getRegPath"}, _LIBC),
    "fopen": ({"hwcLogLine", "hwcTraceOpen"}, _LIBC), "fclose": ({"hwcLogLine"}, _LIBC),
    "fprintf": ({"hwcTrace", "hwcTraceOpen"}, _LIBC), "vfprintf": ({"hwcLogLine"}, _LIBC),
    "fflush": ({"hwcTrace"}, _LIBC), "_fileno": ({"hwcTrace"}, _LIBC), "_get_osfhandle": ({"hwcTrace"}, _LIBC),
    "FlushFileBuffers": ({"hwcTrace"}, "the trace file, to the disk"),
    "GetTickCount": ({"hwcTrace", "hwcTraceOpen"}, "the trace's time stamp"),
    "GetCurrentProcessId": ({"hwcTraceOpen"}, "the trace file's name"),
    "OutputDebugStringA": ({"hwcTraceOpen"}, "a debugger message"),
    "GetVersionExA": ({"getRegPath", "hwcIsOSWin9x"}, "the Windows version"),
    "RegOpenKeyA": ({"getRegPath", "hwcGetenv"}, _REG), "RegQueryValueExA": ({"getRegPath", "hwcGetenv"}, _REG),
    "RegCloseKey": ({"getRegPath", "hwcGetenv"}, _REG),
    "GetDC": ({"getRegPath"}, "the screen DC for the ExtEscape below"),
    "ReleaseDC": ({"getRegPath"}, "the same DC back"),
    "ExtEscape": ({"getRegPath"}, "QUERYESCMODE/QUERYDEVNODE, on Windows 9x only (NT reads the registry): the "
                                  "display driver names the board's devnode - no register, no FIFO"),
    "CreateFileA": ({"CMIOCTLHandler"}, "\\\\.\\CONFIGMG, Windows 9x's configuration manager (no such device on NT)"),
    "DeviceIoControl": ({"CMIOCTLHandler"}, "CONFIGMG_Get_DevNode_Key: the devnode's registry key"),
    "CloseHandle": ({"CMIOCTLHandler"}, "the CONFIGMG handle"),
}

# Accesses the analysis reaches in state D, each allowed with the reason the D at that point is not this
# context's mirror. (file, function, access) -> (count, reason). An entry that is no longer found fails too.
_DETECT = ("board detection, once per process: the body runs only while its static calledP is 0, and grGlideInit "
           "(_GlideInitEnvironment) ran it before any context could open - grSstWinOpen needs a detected board")
_SURFACE = ("the surface API (grSurfaceCreateContextExt / ReleaseContextExt, windowed): it opens or frees ANOTHER "
            "GrGC (_GlideRoot.surfaceGCs), which the shadow never arms (_grShadowOpen is called only by "
            "grSstWinOpenExt); a dirty mirror here would need one process to mix an armed fullscreen context and the "
            "surface API on one board - our ICD opens one or the other (fxapi.c: fxWinOpen, else grSstWinOpen) "
            "[I: no title calls the surface API itself]")
_DETACH = ("the DLL's process detach, after grGlideShutdown closed every context (each close disarms first)")
ALLOW = {
    ("gpci.c", "_grSstDetectResources", "hwcInit"): (3, _DETECT),
    ("gpci.c", "_grSstDetectResources", "hwcMapBoard"): (1, _DETECT),
    ("gpci.c", "_grSstDetectResources", "hwcInitRegisters"): (1, _DETECT),
    ("gpci.c", "DllMain", "hwcUnmapMemory"): (1, _DETACH),
    ("gpci.c", "DllMain", "hwcClearContextData"): (1, _DETACH),
    ("gsfc.c", "grSurfaceCreateContext", "hwcAllocWinContext"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceCreateContext", "hwcMapBoard"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceCreateContext", "hwcInitRegisters"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceCreateContext", "hwcShareContextData"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceReleaseContext", "hwcUnmapMemory9x"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceReleaseContext", "hwcUnlockWinFifo"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceReleaseContext", "hwcFreeWinFifo"): (1, _SURFACE),
    ("gsfc.c", "grSurfaceReleaseContext", "hwcFreeWinContext"): (1, _SURFACE),
}

# functions holding an access that nothing in the build reaches: not exported, address never taken, no caller
_UNCALLED = "no caller in the C build: not exported, its address never taken, not named in minihwc"
DEAD_ACCESS = {
    ("fifo.c", "_grGet32"): (1, _UNCALLED + " (it drains all the same)"),
    ("fifo.c", "_grBumpNGrind"): (2, _UNCALLED + " (bump mode; the shadow refuses it)"),
    ("gerror.c", "_grAssert"): (1, _UNCALLED + " (GR_ASSERT is compiled out of the release build)"),
    ("gsst.c", "_grSstVRetraceOn"): (1, _UNCALLED + " (it drains all the same)"),
}

# where the reached code drains (_grShadowDrain or the wrap)
EXPECTED_DRAINS = {
    ("diget.c", "grGet"), ("diglide.c", "grGlideGetState"), ("fifo.c", "_grCommandTransportMakeRoom"),
    ("fifo.c", "_grHwFifoPtr"), ("fifo.c", "_grHwFifoPtrSlave"), ("gglide.c", "_grBufferNumPending"),
    ("gglide.c", "grBufferSwap"), ("gglide.c", "grGlideSetState"), ("glfb.c", "_grLfbLock"),
    ("glfb.c", "_grLfbUnlock"), ("gsst.c", "_grSstIsBusy"), ("gsst.c", "_grSstStatus"), ("gsst.c", "grFlush"),
    ("gsst.c", "grGetGammaTable"), ("gsst.c", "grLoadGammaTable"), ("gsst.c", "guGammaCorrectionRGB"),
}

# register pointers read or written outside the access macros (comments stripped), with the reason each is safe
RAW_REG = re.compile(r"(?<![\w.>])(hw|(?:gc|ctx)->(?:sstRegs|ioRegs|cRegs)|(?:gc|ctx)->slave(?:Sst|C)Regs\[[^]]*\])"
                     r"\s*->\s*(\w+)")
ACCESS_USE = re.compile(r"(?<![\w])(" + "|".join(sorted(GLIDE_ACCESS, key=len, reverse=True)) + r")\s*\(")

RAW_ALLOW = {
    ("fifo.c", "readPtrL2 = ((readPtrL2 < gc->slaveCRegs[chip]->cmdFifo0.readPtrL)"):
        "_grHwFifoPtr, inside `if (0 && gc->chipCount > 1)`: dead code, and after its drain",
    ("fifo.c", "? readPtrL2 : gc->slaveCRegs[chip]->cmdFifo0.readPtrL) ;"): "the same expression's other half",
}
# (an `&reg->field` is an address, not an access: the C triangle setup's regDataList keeps such addresses, and
# only a debug print reads them)

# the bare stores the C build compiles, and what they store into: (file, function) -> (count, reason)
RAW_STORES = {
    ("fifo.c", "_grCommandTransportMakeRoom"): (3, "the wrap's jump packet, stored into the FIFO itself "
                                                   "(fifoPtr), on the branch where this context's shadow is off "
                                                   "(`if (gc->sf.on) _grShadowWrap(gc); else ...`)"),
}


# ---------------------------------------------------------------------------------------------
# building the analysis input
# ---------------------------------------------------------------------------------------------

def c_build_objects(makefile):
    """The C DLL's objects as Makefile.mingw lists them for build-stack.sh's first h5 build (USE_X86 and every
    asm switch unset, DEBUG unset, TEXUS2 unset): GLIDE_OBJECTS under the Makefile's own conditionals.
    Base names; minihwc's keep their ../../minihwc/ prefix. Every variable a GLIDE_OBJECTS line depends on is
    taken as unset; the Makefile assigning one, or a condition this reader cannot evaluate around such a line,
    fails loudly."""
    lines = [raw.split("#", 1)[0].strip() for raw in re.sub(r"\\\n", " ", makefile).split("\n")]

    def walk(on_line):
        stack = []                       # (value or None, variable)
        for line in lines:
            if not line:
                continue
            m = re.match(r"(ifeq|ifneq)\s*\(\$\((\w+)\),\s*(\w*)\)$", line)
            if m:
                t = m.group(3) == ""
                stack.append((t if m.group(1) == "ifeq" else not t, m.group(2)))
                continue
            m = re.match(r"(ifdef|ifndef)\s+(\w+)$", line)
            if m:
                stack.append((m.group(1) == "ifndef", m.group(2)))
                continue
            if re.match(r"(ifeq|ifneq|ifdef|ifndef)\b", line):
                stack.append((None, None))
                continue
            assert not (line.startswith("else") and line != "else"), f"`{line}`: not read by this evaluator"
            if line == "else":
                v, var = stack[-1]
                stack[-1] = (None if v is None else not v, var)
                continue
            if line == "endif":
                stack.pop()
                continue
            on_line(line, stack)

    guards = set()

    def collect(line, stack):
        if re.match(r"GLIDE_OBJECTS\s*\+?=", line):
            assert all(v is not None for v, _var in stack), \
                f"GLIDE_OBJECTS under a condition this reader cannot evaluate: {line!r}"
            guards.update(var for _v, var in stack)

    walk(collect)
    objs = []

    def evaluate(line, stack):
        nonlocal objs
        active = all(v for v, _var in stack)
        m = re.match(r"(?:override\s+)?(\w+)\s*(?::=|\?=|\+=|=)", line)
        if m and active and m.group(1) in guards:
            raise AssertionError(f"the Makefile sets {m.group(1)}, which this reader takes as unset: {line!r}")
        m = re.match(r"GLIDE_OBJECTS\s*(\+?=)\s*(.*)$", line)
        if m and active:
            names = [w[:-2] for w in m.group(2).split() if w.endswith(".o")]
            objs = names if m.group(1) == "=" else objs + names

    walk(evaluate)
    return objs


def plant(text, names, raw=False):
    """A marker before every use of an access macro in `names` - not on the macros' own #define lines (and
    their continuation lines), so a macro built on another one is marked once, at its use. With `raw`, also a
    RAW_MARK before every bare SET()/SET16()/SETF() outside every #define."""
    rx = "|".join(sorted(names, key=len, reverse=True))
    defline = re.compile(rf"^\s*#\s*define\s+({rx})\b")
    anydef = re.compile(r"^\s*#\s*define\b")
    use = re.compile(rf"(?<![\w])({rx})(\s*\()")
    rawuse = re.compile(r"(?<![\w])(" + "|".join(RAW_STORE) + r")(\s*\()")
    out, skip, inmacro = [], False, False
    for line in text.split("\n"):
        cont = line.rstrip().endswith("\\")
        if skip or defline.match(line):
            out.append(line)
            skip, inmacro = cont, cont
            continue
        if not inmacro and anydef.match(line):
            inmacro = True
        elif not inmacro and raw:
            line = rawuse.sub(lambda m: f"{RAW_MARK}{m.group(1)} {m.group(1)}{m.group(2)}", line)
        out.append(use.sub(lambda m: f"{F.ACCESS_MARK}{m.group(1)} {m.group(1)}{m.group(2)}", line))
        inmacro = inmacro and cont
    return "\n".join(out)


def plant_room(fxcmd):
    a, n = re.subn(r"(#define GR_CHECK_FOR_ROOM\(__n, __p\) \\\n)do \{ \\", r"\1do { " + F.PACKET_MARK + r"(); \\",
                   fxcmd)
    assert n == 1, f"the room check's marker landed {n} times"
    return a


def plant_grant(glfb):
    n = glfb.count(LFB_GRANT + "\n")
    assert n == 1, f"the LFB lock's grant is found {n} times"
    return glfb.replace(LFB_GRANT + "\n", LFB_GRANT.replace("  gc->", "  " + F.ACCESS_MARK + "LFB_GRANT gc->", 1)
                        + "\n")


def plant_tree(pristine):
    """{relpath: text} -> {relpath: text with the markers}"""
    out = {}
    for rel, text in pristine.items():
        if rel.startswith(SRC + "/"):
            t = plant(text, GLIDE_ACCESS, raw=True)
            if rel == f"{SRC}/fxcmd.h":
                t = plant_room(t)
            if rel == f"{SRC}/glfb.c":
                t = plant_grant(t)
        elif rel.startswith(MINIHWC + "/"):
            t = plant(text, GLIDE_ACCESS + HWC_ACCESS)
        else:
            t = text
        out[rel] = t
    return out


STUBS = (("fxgasm.h", "/* stub: assembler offsets, not read by the C build */\n"),
         ("fxinline.h", "/* stub: generated offsets, preprocessing only */\n"),
         ("fxbldno.h", "#define BUILD_NUMBER 1\n"))


class Build:
    """One commit's C build, exported, marked and preprocessed."""

    def __init__(self, commit, root):
        clone = clone_with(commit)
        if clone is None:
            pytest.skip(f"no retro3dfx-glide clone has {commit[:7]} - the shadow FIFO's coverage was NOT checked")
        if MINGW is None:
            pytest.skip("no i686-w64-mingw32-gcc - the shadow FIFO's coverage was NOT checked")
        self.commit, self.root = commit, Path(root)
        pristine_dir = fss.export_tree(clone, commit, self.root / "pristine", design.EXPORT)
        self.pristine = {}
        for p in design.EXPORT:
            for f in sorted((pristine_dir / p).rglob("*")):
                if f.is_file() and f.suffix.lower() in (".c", ".h"):
                    self.pristine[str(f.relative_to(pristine_dir))] = f.read_text(encoding="latin-1")
        self.makefile = (pristine_dir / SRC / "Makefile.mingw").read_text(encoding="latin-1")
        self.cdefs, csetup = design.make_cdefs(self.makefile)
        assert csetup, "the Makefile no longer gives the C build -DGLIDE_USE_C_TRISETUP"
        self.objects = c_build_objects(self.makefile)
        self.glide_tus = [o for o in self.objects if "/" not in o]
        self.hwc_tus = [o.rsplit("/", 1)[1] for o in self.objects if o.startswith("../../minihwc/")]
        self.tree = self.write(self.root / "marked", plant_tree(self.pristine), pristine_dir)
        self.texts = self.preprocess(self.tree, self.glide_tus)

    def write(self, dest, files, pristine_dir):
        if dest.exists():
            shutil.rmtree(dest)
        for p in design.EXPORT:
            for f in (pristine_dir / p).rglob("*"):
                rel = str(f.relative_to(pristine_dir))
                t = dest / rel
                if f.is_dir():
                    t.mkdir(parents=True, exist_ok=True)
                    continue
                t.parent.mkdir(parents=True, exist_ok=True)
                if rel in files:
                    t.write_text(files[rel], encoding="latin-1")
                else:
                    shutil.copyfile(f, t)
        for stub, body in STUBS:
            (dest / SRC / stub).write_text(body)
        return dest

    def overlay(self, dest, changed):
        """The marked tree with `changed` ({relpath: pristine text, mutated}) marked and written over it;
        every other file a symlink into the marked tree."""
        if dest.exists():
            shutil.rmtree(dest)
        marked = plant_tree(changed)
        for p in design.EXPORT:
            for f in (self.tree / p).rglob("*"):
                rel = str(f.relative_to(self.tree))
                t = dest / rel
                if f.is_dir():
                    t.mkdir(parents=True, exist_ok=True)
                    continue
                t.parent.mkdir(parents=True, exist_ok=True)
                if rel in marked:
                    t.write_text(marked[rel], encoding="latin-1")
                else:
                    t.symlink_to(f)
        for stub, _body in STUBS:
            if not (dest / SRC / stub).exists():
                (dest / SRC / stub).symlink_to(self.tree / SRC / stub)
        return dest

    def preprocess(self, tree, tus, minihwc=False):
        s = tree / SRC
        inc = ["-I.", "-I../../incsrc", "-I../../minihwc"] + [f"-I{tree / p}" for p in design.EXPORT[3:]]

        def pp(name):
            path = f"../../minihwc/{name}.c" if minihwc else f"{name}.c"
            r = subprocess.run([MINGW, "-m32", "-E", *self.cdefs, design.C_SETUP, *design.OPT, *inc, path],
                               cwd=s, capture_output=True, timeout=300)
            assert r.returncode == 0, f"{path} did not preprocess: {r.stderr.decode('latin-1')[-800:]}"
            return name, r.stdout.decode("latin-1")

        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as ex:
            return dict(ex.map(pp, tus))

    def minihwc_source(self):
        return "".join(t for rel, t in self.pristine.items() if rel.startswith(MINIHWC + "/") and rel.endswith(".c"))

    def analyse(self, texts=None, rules=COND_RULES, harmless=HARMLESS):
        return F.run(texts if texts is not None else self.texts, self.minihwc_source(), set(harmless), rules)


# P1 (094m) and P2 (094n): P2 changes only the shadow's own files (h5shadow.h, h5shadowx.h, shadowfifo.c),
# so every claim, rule and mutation here holds for it unchanged - run on both pins
@pytest.fixture(scope="module", params=(SHADOW, SHADOW_P2), ids=("p1", "p2"))
def shadow(request, tmp_path_factory):
    b = Build(request.param, tmp_path_factory.mktemp("cov") / request.param[:8])
    b.result = b.analyse()
    return b


def grouped(uncovered):
    return collections.Counter((fl, fn, what) for fl, _ln, fn, what, _prov in uncovered)


def coverage_problems(result):
    probs = []
    got = grouped(result["uncovered"])
    for k, n in sorted(got.items()):
        if k not in ALLOW:
            ex = [u for u in result["uncovered"] if (u[0], u[2], u[3]) == k]
            probs.append(f"NOT DRAINED: {k[2]} in {k[1]}() at "
                         + ", ".join(f"{u[0]}:{u[1]} (dirty from {u[4]})" for u in ex))
        elif n != ALLOW[k][0]:
            probs.append(f"{k}: {n} accesses in state D, ALLOW says {ALLOW[k][0]}")
    for k in sorted(set(ALLOW) - set(got)):
        probs.append(f"ALLOW names {k}, which the analysis no longer reaches in state D - delete the entry")
    return probs


# ---------------------------------------------------------------------------------------------
# the claim
# ---------------------------------------------------------------------------------------------

def test_every_access_is_drained_or_allowed(shadow):
    probs = coverage_problems(shadow.result)
    assert not probs, "\n".join(probs)


def test_the_analysis_saw_the_whole_build(shadow):
    r = shadow.result
    assert sorted(shadow.texts) == sorted(shadow.glide_tus)
    assert {"fifostat", "shadowfifo", "gxdraw", "glfb", "gsst", "gglide"} <= set(shadow.glide_tus), \
        f"the C build's objects read from the Makefile look wrong: {shadow.glide_tus}"
    assert {"minihwc", "hwcaaf"} <= set(shadow.hwc_tus), shadow.hwc_tus
    assert not r["outside"], f"markers outside every function the reader found (code it lost): {r['outside'][:10]}"
    assert not r["unsound"], ("a drain (or a call that always drains) the code may skip while the model counts it - "
                              f"after a short-circuit or a ?:, or not a statement of its own: {r['unsound']}")
    assert len(r["functions"]) >= 450, len(r["functions"])
    assert len(r["accesses"]) >= 70 and len(r["packets"]) >= 150, (len(r["accesses"]), len(r["packets"]))
    names = {f.name for k, f in r["functions"].items() if k in r["roots"]}
    want = {"DllMain", "grBufferSwap", "grLfbLock", "grLfbUnlock", "grSstWinOpen", "grSstWinClose", "grGet",
            "grFlush", "grFinish", "grGlideGetState", "grGlideSetState", "_grCommandTransportMakeRoom"}
    assert want <= names, f"not taken as reachable from outside: {sorted(want - names)}"
    drains = {(fl, fn) for fl, fn, _what in r["drains"]}
    assert drains == EXPECTED_DRAINS, (f"drains in reached code: new {sorted(drains - EXPECTED_DRAINS)}, "
                                       f"gone {sorted(EXPECTED_DRAINS - drains)}")
    dead = r["dead_accesses"]
    want_dead = {k: v[0] for k, v in DEAD_ACCESS.items()}
    assert dead == want_dead, f"functions with an access that nothing reaches: {dead}, expected {want_dead}"


# ---------------------------------------------------------------------------------------------
# the model's premises
# ---------------------------------------------------------------------------------------------

def _fn_tokens(texts):
    """name@file -> (Fn) for every function of the preprocessed TUs"""
    out = {}
    for tu in sorted(texts):
        toks, where = F.tokens_of(texts[tu])
        for f in F.functions(toks, where, tu):
            out.setdefault(F.key(f), f)
    return out


def _assignments(fns, field):
    """(file, function, left side, value, token index) for every `<...field> = value` (not ==) in a function
    body; the left side is the whole lvalue (gc->sf.on, e.windowed, gcFifo->autoBump)"""
    out = []
    for f in fns.values():
        t = f.toks
        for i in range(f.a, f.b - 1):
            if t[i][1] != field or t[i + 1][1] != "=" or (i + 2 < f.b and t[i + 2][1] == "="):
                continue
            k = i
            while k - 2 >= f.a and t[k - 1][1] in (".", "->") and t[k - 2][0] == "id":
                k -= 2
            lhs = "".join(x[1] for x in t[k:i + 1])
            j, d = i + 2, 0
            while j < f.b and not (d == 0 and t[j][1] in (";", ",", ")")):
                d += t[j][1] in "([{"
                d -= t[j][1] in ")]}"
                j += 1
            out.append((f.file, f.name, lhs, "".join(x[1] for x in t[i + 2:j]), i))
    return out


def _calls(fns, name):
    out = []
    for f in fns.values():
        t = f.toks
        for i in range(f.a, f.b - 1):
            if t[i][1] == name and t[i + 1][1] == "(" and t[i - 1][1] not in ("->", "."):
                out.append((f.file, f.name, i))
    return out


def _body(fns, name):
    found = [f for f in fns.values() if f.name == name]
    if len(found) != 1:
        return None
    f = found[0]
    return "".join(x[1] for x in f.toks[f.a:f.b])


FALSY = {"0", "((FxBool)0)", "(0)", "0x0"}


def premise_problems(texts, hwc_texts):
    """The premises of COND_RULES, read from the preprocessed build (and minihwc's TUs)."""
    fns = _fn_tokens(texts)
    hfns = _fn_tokens(hwc_texts)
    probs = []
    # _grShadowArmed: H5SF_DRAIN's false branch is O only if an armed context is always counted
    mods = []
    for f in fns.values():
        t = f.toks
        for i in range(f.a, f.b):
            if t[i][1] != "_grShadowArmed":
                continue
            nxt, prv = t[i + 1][1], t[i - 1][1]
            if nxt in ("++", "--") or (nxt.endswith("=") and nxt not in ("==", "!=", "<=", ">=")):
                mods.append((f.file, f.name, nxt))
            elif prv in ("++", "--"):
                mods.append((f.file, f.name, prv))
    if sorted(mods) != [("h5shadowx.h", "_grShadowArm", "++"), ("h5shadowx.h", "_grShadowDisarm", "--")]:
        probs.append(f"_grShadowArmed is changed at {sorted(mods)}: only _grShadowArm (++) and _grShadowDisarm (--)")
    ons = sorted((fl, fn, v) for fl, fn, lhs, v, _i in _assignments(fns, "on") if lhs.endswith("sf.on"))
    if ons != [("h5shadowx.h", "_grShadowArm", "1"), ("h5shadowx.h", "_grShadowDisarm", "0")]:
        probs.append(f"sf.on is set at {ons}: only _grShadowArm (1) and _grShadowDisarm (0)")
    arm, dis = _body(fns, "_grShadowArm"), _body(fns, "_grShadowDisarm")
    if arm is None or "gc->sf.on=1;_grShadowArmed++;" not in arm:
        probs.append("_grShadowArm does not count the context as it arms it (gc->sf.on = 1; _grShadowArmed++;)")
    if dis is None or not dis.startswith("longd;if(!gc||!gc->sf.on)return;") \
            or "if(_grShadowArmed)_grShadowArmed--;" not in dis:
        probs.append("_grShadowDisarm no longer returns for a context that is not armed before it uncounts one")
    # only grSstWinOpen arms a context, and the open hands the refusals what the rules rely on
    opens = sorted((fl, fn) for fl, fn, _i in _calls(fns, "_grShadowOpen"))
    if opens != [("gsst.c", "grSstWinOpenExt")]:
        probs.append(f"_grShadowOpen is called from {opens}: only grSstWinOpenExt may arm a context")
    op = _body(fns, "_grShadowOpen") or ""
    for need in ("e.windowed=gc->windowed;", "e.autoBump=gc->cmdTransportInfo.autoBump;", "e.aaf=hwcAafOn!=0;"):
        if need not in op:
            probs.append(f"_grShadowOpen no longer hands the refusals {need}")
    # windowed: an armed context never becomes windowed
    for fl, fn, lhs, v, _i in _assignments(fns, "windowed"):
        if "->" in lhs and v not in FALSY and (fl, fn) != ("gsfc.c", "grSurfaceCreateContext"):
            probs.append(f"{lhs} = {v} in {fn}() ({fl}): only the surface API's own contexts are windowed")
    # autoBump: set by the open before it arms, or for a surface context
    open_at = [i for fl, fn, i in _calls(fns, "_grShadowOpen") if (fl, fn) == ("gsst.c", "grSstWinOpenExt")]
    for fl, fn, lhs, v, i in _assignments(fns, "autoBump"):
        if not (lhs.endswith("cmdTransportInfo.autoBump") or lhs.endswith("gcFifo->autoBump")):
            continue                     # the environment's default, or the open's own copy (e.autoBump)
        if (fl, fn) == ("gsst.c", "grSstWinOpenExt") and open_at and i < min(open_at):
            continue
        if (fl, fn) == ("gsfc.c", "_grSurfaceAttachFifo"):
            continue
        probs.append(f"{lhs} = {v} in {fn}() ({fl}): only grSstWinOpenExt before its arm, or a surface context")
    # grPixelSample: the AA refusal (R_AA) reads it at the open; nothing may change it after the arm
    if "e.pixelSample=(int)gc->grPixelSample;" not in op:
        probs.append("_grShadowOpen no longer hands the refusals e.pixelSample = (int) gc->grPixelSample;")
    for fl, fn, lhs, v, i in _assignments(fns, "grPixelSample"):
        if (fl, fn) == ("gsst.c", "grSstWinOpenExt") and open_at and i < min(open_at):
            continue
        if (fl, fn) == ("gsfc.c", "grSurfaceSetRenderingSurface"):
            continue                     # a surface context: windowed, refused at its open (R_WINDOWED)
        probs.append(f"{lhs} = {v} in {fn}() ({fl}): grPixelSample may change only in grSstWinOpenExt before "
                     "its arm, or for a surface context")
    # the transport: handed to the application only by _grCommandTransportInfo, with the shadow off first (the
    # application then writes the FIFO itself, through pointers that must be the card's)
    outs = sorted({(f.file, f.name) for f in fns.values()
                   if "return&gc->cmdTransportInfo;" in "".join(x[1] for x in f.toks[f.a:f.b])})
    if outs != [("fifo.c", "_grCommandTransportInfo")]:
        probs.append(f"&gc->cmdTransportInfo is returned from {outs}: only _grCommandTransportInfo may hand it out")
    ti = _body(fns, "_grCommandTransportInfo") or ""
    at_off, at_ret = ti.find("_grShadowTransport(gc);"), ti.find("return&gc->cmdTransportInfo;")
    if at_off < 0 or at_ret < 0 or at_off > at_ret:
        probs.append("_grCommandTransportInfo hands out the transport without _grShadowTransport(gc) before it")
    tcalls = sorted((fl, fn) for fl, fn, _i in _calls(fns, "_grShadowTransport"))
    if tcalls != [("fifo.c", "_grCommandTransportInfo")]:
        probs.append(f"_grShadowTransport is called from {tcalls}: only _grCommandTransportInfo")
    # hwcAafOn: decided once, at init, before any open
    aaf = sorted({(fl, fn) for fl, fn, lhs, v, _i in _assignments(fns, "hwcAafOn") + _assignments(hfns, "hwcAafOn")
                  if lhs == "hwcAafOn"})
    if aaf != [("hwcaaf.c", "hwcAafEnv")]:
        probs.append(f"hwcAafOn is assigned in {aaf}: only hwcAafEnv")
    env = sorted((fl, fn) for fl, fn, _i in _calls(fns, "hwcAafEnv") + _calls(hfns, "hwcAafEnv"))
    if env != [("gpci.c", "_GlideInitEnvironment")]:
        probs.append(f"hwcAafEnv is called from {env}: only _GlideInitEnvironment")
    init = _body(fns, "_GlideInitEnvironment") or ""
    if "if(_GlideRoot.initialized)return;" not in init[:200]:
        probs.append("_GlideInitEnvironment no longer runs once (if (_GlideRoot.initialized) return;)")
    inits = sorted((fl, fn) for fl, fn, _i in _calls(fns, "_GlideInitEnvironment"))
    if inits != [("diglide.c", "grGlideInit")]:
        probs.append(f"_GlideInitEnvironment is called from {inits}: only grGlideInit")
    # a lost context: every later drain discards
    for name in ("_grShadowDrain", "_grShadowPacketEnd", "_grShadowRoom"):
        body = _body(fns, name) or ""
        if "h5sfLost(gc)" not in body or "h5sfDiscard(gc)" not in body:
            probs.append(f"{name} no longer discards for a lost context")
    return probs


@pytest.fixture(scope="module")
def hwc_texts(shadow):
    return shadow.preprocess(shadow.tree, shadow.hwc_tus, minihwc=True)


def test_the_rules_hold(shadow, hwc_texts):
    probs = premise_problems(shadow.texts, hwc_texts)
    assert not probs, "\n".join(probs)


def harmless_problems(hwc_texts, harmless=HARMLESS):
    fns = {}
    for tu in sorted(hwc_texts):
        toks, where = F.tokens_of(hwc_texts[tu])
        for f in F.functions(toks, where, tu):
            fns.setdefault(f.name, f)
    probs, external = [], collections.defaultdict(set)
    for name in sorted(harmless):
        if name not in fns:
            probs.append(f"{name}: no definition in minihwc")
            continue
        seen, todo = set(), [name]
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            f = fns[n]
            t = f.toks
            for i in range(f.a, f.b):
                k, x, pos = t[i]
                if x.startswith(F.ACCESS_MARK):
                    probs.append(f"{name} -> {n}(): {x[len(F.ACCESS_MARK):]} at {f.where(pos)}")
                elif k == "id" and i + 1 < f.b and t[i + 1][1] == "(" and x not in F.KW \
                        and not x.startswith("__builtin"):
                    if t[i - 1][1] in ("->", "."):
                        probs.append(f"{name} -> {n}(): an indirect call {x}() at {f.where(pos)}")
                    elif x in fns:
                        todo.append(x)
                    else:
                        external[x].add(n)
                elif x == "(" and t[i - 1][1] == ")" and t[F.match_back(t, i - 1, "(", ")") + 1][1] == "*":
                    probs.append(f"{name} -> {n}(): a call through a pointer at {f.where(pos)}")
    want = {x: callers for x, (callers, _why) in HARMLESS_EXTERNAL.items()}
    if dict(external) != want:
        new = sorted((x, sorted(c - want.get(x, set()))) for x, c in external.items() if c - want.get(x, set()))
        gone = sorted((x, sorted(c - external.get(x, set()))) for x, c in want.items() if c - external.get(x, set()))
        probs.append(f"the harmless calls reach outside minihwc: new {new}, no longer {gone} (HARMLESS_EXTERNAL)")
    return probs


def test_the_harmless_calls_touch_nothing(hwc_texts):
    probs = harmless_problems(hwc_texts)
    assert not probs, "\n".join(probs)


def _strip_comments(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def raw_register_problems(pristine, tus):
    """In the build's .c files: a register pointer dereferenced outside an access macro (an address taken with
    `&` is not an access)."""
    probs = []
    for tu in sorted(tus):
        rel = f"{SRC}/{tu}.c"
        fl = f"{tu}.c"
        for n, line in enumerate(_strip_comments(pristine[rel]).split("\n"), 1):
            if line.lstrip().startswith("#") or ACCESS_USE.search(line) or (fl, line.strip()) in RAW_ALLOW:
                continue
            for m in RAW_REG.finditer(line):
                if line[:m.start()].rstrip().endswith("&"):
                    continue
                probs.append(f"{fl}:{n}: a register pointer outside the access macros: {line.strip()}")
                break
    return probs


def raw_stores(texts):
    """(file, function) -> number of bare SET()s the build compiles; markers in no function come back as
    ("?", "?")"""
    out = collections.Counter()
    for tu in sorted(texts):
        toks, where = F.tokens_of(texts[tu])
        inside = set()
        for f in F.functions(toks, where, tu):
            for i in range(f.a, f.b):
                if toks[i][1].startswith(RAW_MARK):
                    out[(where(toks[i][2])[0], f.name)] += 1
                    inside.add(i)
        for i, t in enumerate(toks):
            if t[1].startswith(RAW_MARK) and i not in inside:
                out[("?", "?")] += 1
    return dict(out)


def raw_store_problems(texts):
    got, want = raw_stores(texts), {k: v[0] for k, v in RAW_STORES.items()}
    return [] if got == want else [f"bare SET()s compiled: {got}, RAW_STORES says {want} - a new one must say "
                                   "whether it stores into the FIFO, the LFB or a register"]


def test_no_register_is_read_outside_the_macros(shadow):
    probs = raw_register_problems(shadow.pristine, shadow.glide_tus) + raw_store_problems(shadow.texts)
    assert not probs, "\n".join(probs)
    found = {(rel.rsplit("/", 1)[1], line.strip()) for rel, text in shadow.pristine.items()
             if rel.startswith(SRC + "/") for line in _strip_comments(text).split("\n")}
    assert set(RAW_ALLOW) <= found, f"RAW_ALLOW names lines that are gone: {sorted(set(RAW_ALLOW) - found)}"


# ---------------------------------------------------------------------------------------------
# mutations: each must be caught
# ---------------------------------------------------------------------------------------------

def sub1(old, new):
    def f(text):
        assert text.count(old) == 1, f"the mutation's anchor is found {text.count(old)} times: {old!r}"
        return text.replace(old, new)
    return f


def unlock_as_094k(text):
    k = show(K094, f"{SRC}/glfb.c")
    if k is None:
        pytest.skip(f"no clone has {K094[:7]} - the 094k _grLfbUnlock mutation was NOT run")
    rx = re.compile(r"static FxBool _grLfbUnlock \(.*?\n\} /\* _grLfbUnlock \*/", re.S)
    old, new = rx.findall(text), rx.findall(k)
    assert len(old) == 1 and len(new) == 1, (len(old), len(new))
    assert "H5SF_DRAIN" in old[0] and "H5SF_DRAIN" not in new[0]
    return text.replace(old[0], new[0])


G = SRC + "/"
MUTATIONS = {
    # a drain removed: the access after it is in state D
    "unlock_no_drain_after_its_packets": (G + "glfb.c", sub1(
        "H5SF_DRAIN(gc, H5SF_D_UNLOCK); /* [retro3dfx SHADOWFIFO] the unlock's own packets", "/*"),
        ("uncovered", "glfb.c", "_grLfbUnlock")),
    "lock_no_drain_before_the_idle": (G + "glfb.c", sub1(
        "H5SF_DRAIN(gc, H5SF_D_LOCK); /* [retro3dfx SHADOWFIFO] after the lock's own packets", "/*"),
        ("uncovered", "glfb.c", "_grLfbLock")),
    "status_no_drain": (G + "gsst.c", sub1(
        "H5SF_DRAIN(gc, H5SF_D_STATUS); /* [retro3dfx SHADOWFIFO] the catch-all", "/*"),
        ("uncovered", "gsst.c", "_grSstStatus")),
    "hwfifoptr_no_drain": (G + "fifo.c", sub1(
        "H5SF_DRAIN(gc, H5SF_D_HWPTR); /* [retro3dfx SHADOWFIFO] the read pointer", "/*"),
        ("uncovered", "fifo.c", "_grHwFifoPtr")),
    # a new direct access with no drain before it
    "flush_reads_before_its_drain": (G + "gsst.c", sub1(
        "  H5SF_DRAIN(gc, H5SF_D_FLUSH);", "  (void) GR_CAGP_GET(depth); H5SF_DRAIN(gc, H5SF_D_FLUSH);"),
        ("uncovered", "gsst.c", "grFlush")),
    # a packet between a drain and its access
    "packet_between_gamma_drain_and_dac": (G + "gsst.c", sub1(
        "hwcGammaTable(gc->bInfo, nentries, red, green, blue);",
        "grBufferClear(0, 0, 0); hwcGammaTable(gc->bInfo, nentries, red, green, blue);"),
        ("uncovered", "gsst.c", "grLoadGammaTable")),
    # a packet inside the lock after its drain: the window would open with unsent bytes
    "packet_before_the_lfb_grant": (G + "glfb.c", sub1(
        "        /* Increment lock count */", "        grBufferClear(0, 0, 0);\n        /* Increment lock count */"),
        ("uncovered", "glfb.c", "_grLfbLock")),
    # the drain on one branch only
    "pending_drain_on_one_branch": (G + "gglide.c", sub1(
        "  H5SF_DRAIN(gc, H5SF_D_PENDING);", "  if (gc->chipCount > 1) H5SF_DRAIN(gc, H5SF_D_PENDING);"),
        ("uncovered", "gglide.c", "_grBufferNumPending")),
    # 094k's unlock, as the design says it must fail
    "unlock_as_094k": (G + "glfb.c", unlock_as_094k, ("uncovered", "glfb.c", "_grLfbUnlock")),
    # a drain the code can skip, which the model would count
    "drain_after_a_short_circuit": (G + "gsst.c", sub1(
        "H5SF_DRAIN(gc, H5SF_D_STATUS); /* [retro3dfx SHADOWFIFO] the catch-all",
        "(void) (gc->chipCount > 1 && (_grShadowDrain(gc, H5SF_D_STATUS), 1)); /*"),
        ("unsound", "gsst.c", "_grSstStatus")),
    # the premises
    "armed_not_counted": (G + "h5shadowx.h", sub1("  _grShadowArmed++;\n", "\n"),
                          ("premise", "_grShadowArmed")),
    "windowed_after_the_arm": (G + "gsst.c", sub1("_grShadowOpen(gc);", "_grShadowOpen(gc); gc->windowed = FXTRUE;"),
                               ("premise", "windowed")),
    "bump_after_the_arm": (G + "gsst.c", sub1(
        "_grShadowOpen(gc);", "_grShadowOpen(gc); gc->cmdTransportInfo.autoBump = FXFALSE;"),
        ("premise", "autoBump")),
    "aaf_switched_late": (G + "gglide.c", sub1("if (hwcAafOn) _grAafSwap(gc);", "hwcAafOn = 1; if (hwcAafOn) _grAafSwap(gc);"),
                          ("premise", "hwcAafOn")),
    "a_surface_context_armed": (G + "gsfc.c", sub1("ctx->windowed = FXTRUE;", "ctx->windowed = FXTRUE; _grShadowOpen(ctx);"),
                                ("premise", "_grShadowOpen")),
    # the reviews (2026-12-23): the AA refusal's input, and the transport's disarm
    "pixel_sample_after_the_arm": (G + "gsst.c", sub1("_grShadowOpen(gc);", "_grShadowOpen(gc); gc->grPixelSample = 2;"),
                                   ("premise", "grPixelSample")),
    "pixel_sample_not_handed": (G + "shadowfifo.c", sub1("e.pixelSample = (int) gc->grPixelSample;", "e.pixelSample = 1;"),
                                ("premise", "e.pixelSample")),
    "transport_handed_out_armed": (G + "fifo.c", sub1(
        "_grShadowTransport(gc); /* [retro3dfx SHADOWFIFO] the shadow goes off", "/*"),
        ("premise", "_grShadowTransport")),
    "harmless_call_reaches_the_miniport": (MINIHWC + "/minihwc.c", sub1(
        "return (hwcTraceLevel() > 0) ? FXTRUE : FXFALSE;",
        "DeviceIoControl(0, 0, 0, 0, 0, 0, 0, 0); return (hwcTraceLevel() > 0) ? FXTRUE : FXFALSE;"),
        ("harmless", "the harmless calls reach outside minihwc")),
    "harmless_call_reaches_the_card": (MINIHWC + "/minihwc.c", sub1(
        "return (hwcTraceLevel() > 0) ? FXTRUE : FXFALSE;",
        "hwcWaitIdleBounded(0); return (hwcTraceLevel() > 0) ? FXTRUE : FXFALSE;"),
        ("harmless", "hwcTraceOn")),
    "raw_register_store": (G + "gsst.c", sub1(
        "  H5SF_DRAIN(gc, H5SF_D_FLUSH);", "  H5SF_DRAIN(gc, H5SF_D_FLUSH); { FxU32 *p = (FxU32 *) gc->tex_ptr; SET(*p, 0); }"),
        ("rawstore", "gsst.c", "grFlush")),
    "raw_register_read": (G + "fifo.c", sub1(
        "        readPtrL2 = GET(gc->cRegs->cmdFifo0.readPtrL);\n      } while",
        "        readPtrL2 = GET(gc->cRegs->cmdFifo0.readPtrL);\n        status = gc->cRegs->cmdFifo0.depth;\n      } while"),
        ("raw", "fifo.c")),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_the_mutation_is_caught(shadow, hwc_texts, tmp_path, name):
    rel, mutate, (kind, *what) = MUTATIONS[name]
    changed = {rel: mutate(shadow.pristine[rel])}
    if kind == "raw":
        pristine = dict(shadow.pristine, **changed)
        probs = raw_register_problems(pristine, shadow.glide_tus)
        assert any(p.startswith(what[0] + ":") for p in probs), f"{name} was NOT caught: {probs}"
        return
    tree = shadow.overlay(tmp_path / "ov", changed)
    try:
        if rel.endswith(".c") and rel.startswith(G):
            tus = [rel.rsplit("/", 1)[1][:-2]]
        elif rel.startswith(G):
            tus = shadow.glide_tus           # a header: every TU again
        else:
            tus = []
        texts = dict(shadow.texts, **shadow.preprocess(tree, tus))
        if kind == "harmless":
            probs = harmless_problems(shadow.preprocess(tree, shadow.hwc_tus, minihwc=True))
            assert any(p.startswith(what[0]) for p in probs), f"{name} was NOT caught: {probs}"
            return
        if kind == "rawstore":
            got = raw_stores(texts)
            assert got.get(tuple(what), 0) > RAW_STORES.get(tuple(what), (0,))[0] and raw_store_problems(texts), \
                f"{name} was NOT caught: {got}"
            return
        if kind == "premise":
            probs = premise_problems(texts, hwc_texts)
            assert any(what[0] in p for p in probs), f"{name} was NOT caught: {probs}"
            return
        r = shadow.analyse(texts)
        if kind == "unsound":
            assert any((u[0], u[2]) == tuple(what) for u in r["unsound"]), f"{name} was NOT caught: {r['unsound']}"
            return
        base = set(grouped(shadow.result["uncovered"]))
        new = {(fl, fn) for fl, fn, _what in set(grouped(r["uncovered"])) - base}
        assert tuple(what) in new, f"{name} was NOT caught: new uncovered {sorted(new)}"
        assert coverage_problems(r), name
    finally:
        shutil.rmtree(tree, ignore_errors=True)


def test_094k_as_a_whole_fails(tmp_path_factory):
    """094k (83a06f2) has no drains: run as if armed, its accesses must come out in state D."""
    b = Build(K094, tmp_path_factory.mktemp("cov094k") / K094[:8])
    try:
        r = b.analyse()
        fns = {(fl, fn) for fl, _ln, fn, _what, _p in r["uncovered"]}
        for want in (("glfb.c", "_grLfbUnlock"), ("glfb.c", "_grLfbLock"), ("gsst.c", "_grSstStatus"),
                     ("diget.c", "grGet"), ("fifo.c", "_grHwFifoPtr"), ("gsst.c", "grLoadGammaTable")):
            assert want in fns, f"094k's {want} is not reported: {sorted(fns)[:20]}"
        assert coverage_problems(r)
    finally:
        shutil.rmtree(b.root, ignore_errors=True)
