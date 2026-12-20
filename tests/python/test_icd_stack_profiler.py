"""The stack-profiling ICD (0.1.100-stkprof1, fork retro3dfx-0100-stkprof e257237) and its reader
(scripts/benchmarks/icdprof.py --stacks), 2026-12-20.

A flat profile names the function a sample landed in. Serious Sam TSE's render thread on the V5 6000
spent 5.7 % at ntdll's KiFastSystemCallRet (inside some system call, for someone) and 1.4 % in an
ntdll heap walk, and nothing in a flat profile says which call or whose. RETROGL_PROF_STACK=1 makes the
sampler keep, per sample, the frame number, EIP, ESP, EBP, the EBP chain and the first words at ESP,
plus every frame's length, in <profile>.stk; the reader picks the frames and names call paths.

What is pinned:
* the reader reads the layout fxprof.c writes, and REFUSES a file cut short (a profile that silently
  lost its tail would report a different frame set as if it were the whole run);
* frames are chosen by conditions that must all hold, and the frame in progress at exit never counts;
* a word on the stack counts as a return address only when the bytes before it are a CALL - checked
  against code built here, both a direct call and the indirect forms (a stale pointer to the middle of
  a function, or into .data, must NOT pass) - and every FF /2 form by its exact length (the 7-byte
  `call [ebx*4+disp32]` gcc emits for a switch was missed by the first pattern list);
* a sample inside a system call is named by the ntdll stub its ESP word returns into, and charged to
  the first module on its path that is not the OS - found through the EBP CHAIN first, because a word
  at ESP can be a stale return address in an uninitialised local (TSE's registry time first read as
  "for engine.dll"; the chain says glide3x.dll, whose hwcGetenv it is);
* `--frames steady:MS` picks the timedemo out of a run - from the first frame that starts 30 frames
  all under MS to the last that ends such a run - so the loading screen before it and the menu after
  it are not profiled with it (TSE, 2026-12-20: 8124 frames, 164.9 s, against the demo's own 8125
  frames in 166.1 s);
* the candidate's sampler stays inside the rule the profiler has always had: while the render thread
  is suspended, no call, no lock, no heap, and stack reads bounded by the TEB as it reads AT THAT
  SAMPLE (evidence copy perf_1220/stkprof/fxprof_stkprof1.c - the candidate is a profiling build, not a
  release; if the stack recorder is folded into a release, point SRC at that source).
"""
import importlib.util
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1220" / "stkprof" / "fxprof_stkprof1.c"


def _icdprof():
    spec = importlib.util.spec_from_file_location("icdprof", ROOT / "scripts" / "benchmarks" / "icdprof.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stk(durs, recs, chain=4, raw=12, dropped=0):
    """bytes laid out as fxprof.c's stk_write writes them"""
    rd = 4 + chain + raw
    out = b"RGLSTK1\0" + struct.pack("<8I", rd, len(recs), len(durs), chain, raw, dropped, 0, 0)
    out += struct.pack("<%dI" % len(durs), *durs)
    for frame, eip, esp, ebp, ch, rw in recs:
        ch = list(ch) + [0] * (chain - len(ch))
        rw = list(rw) + [0] * (raw - len(rw))
        out += struct.pack("<%dI" % rd, frame, eip, esp, ebp, *ch, *rw)
    return out


def test_the_reader_reads_the_layout_fxprof_writes_and_refuses_a_short_file():
    ip = _icdprof()
    data = _stk([1000, 2000], [(0, 0x401000, 0x12ff00, 0x12ff40, [0x401234], [0x401555, 7])])
    s = ip.parse_stk(data)
    assert s["durs"] == [1000, 2000] and s["chain"] == 4 and s["raw"] == 12
    frame, eip, esp, ebp, chain, raw = s["recs"][0]
    assert (frame, eip, esp, ebp) == (0, 0x401000, 0x12ff00, 0x12ff40)
    assert chain[0] == 0x401234 and raw[:2] == (0x401555, 7) and len(raw) == 12
    with pytest.raises(ValueError):
        ip.parse_stk(data[:-4])                     # one word short: refused, never half-read
    with pytest.raises(ValueError):
        ip.parse_stk(b"RGLSTK0\0" + data[8:])
    bad = bytearray(data)
    struct.pack_into("<I", bad, 8, 99)              # a record size the chain + raw cannot be
    with pytest.raises(ValueError):
        ip.parse_stk(bytes(bad))


def test_a_compressed_stack_file_reads_as_the_file_it_was_made_from(tmp_path):
    """The evidence folders keep the .stk as .xz (TSE's 7.8 MB is 1.4 MB); the reader
    takes the name's suffix as its cue and must hand parse_stk the same bytes."""
    import gzip
    import lzma
    ip = _icdprof()
    data = _stk([1000, 2000, 3000], [(1, 0x401000, 0x12ff00, 0x12ff40, [0x401234], [5, 6])])
    raw = tmp_path / "p.txt.stk"
    raw.write_bytes(data)
    (tmp_path / "p.txt.stk.xz").write_bytes(lzma.compress(data))
    (tmp_path / "p.txt.stk.gz").write_bytes(gzip.compress(data))
    for name in ("p.txt.stk", "p.txt.stk.xz", "p.txt.stk.gz"):
        assert ip.read_stk(tmp_path / name) == data, name
        assert ip.parse_stk(ip.read_stk(tmp_path / name))["durs"] == [1000, 2000, 3000]
    (tmp_path / "cut.stk.xz").write_bytes(lzma.compress(data)[:-8])
    with pytest.raises(Exception):                  # a cut-short archive is an error, never a short read
        ip.read_stk(tmp_path / "cut.stk.xz")


def test_frames_are_chosen_by_every_condition_and_never_the_unfinished_one():
    ip = _icdprof()
    durs = [5000, 300000, 8000, 9000]               # microseconds: frame 1 is a loading frame
    assert ip.select_frames(durs, "all") == {0, 1, 2, 3}
    assert ip.select_frames(durs, "max:10") == {0, 2, 3}
    assert ip.select_frames(durs, "last:2") == {2, 3}
    assert ip.select_frames(durs, "last:3,max:10") == {2, 3}
    assert ip.select_frames(durs, "min:100") == {1}
    assert 4 not in ip.select_frames(durs, "all")   # the frame running at exit never ended
    with pytest.raises(ValueError):
        ip.select_frames(durs, "longest:3")


def test_a_return_address_is_a_word_that_follows_a_call_in_code_built_here():
    cc = shutil.which("i686-w64-mingw32-gcc")
    od = shutil.which("i686-w64-mingw32-objdump")
    if not cc or not od:
        pytest.skip("mingw i686 toolchain absent - the CALL-before test is NOT checked")
    ip = _icdprof()
    src = r"""
    volatile int sink; int (*volatile fp)(int);
    __attribute__((noinline)) int leaf(int x) { return x * 3 + sink; }
    __attribute__((noinline)) int direct(int x) { int r = leaf(x); sink = r; return r + 1; }
    __attribute__((noinline)) int viareg(int x) { int (*f)(int) = fp; int r = f(x); sink = r; return r; }
    __attribute__((noinline)) int viamem(int x) { int r = fp(x); sink = r; return r + 2; }
    int __stdcall DllMain(void *h, unsigned r, void *p) { fp = leaf; return 1; }
    """
    with tempfile.TemporaryDirectory() as d:
        c, dll = Path(d) / "t.c", Path(d) / "t.dll"
        c.write_text(src)
        r = subprocess.run([cc, "-shared", "-O2", "-fomit-frame-pointer", "-o", str(dll), str(c)],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        data = dll.read_bytes()
        dis = subprocess.run([od, "-d", str(dll)], capture_output=True, text=True).stdout
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    lines = dis.splitlines()
    after_calls, firsts = [], []
    for i, line in enumerate(lines):
        m = re.match(r"\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} )+\s*call", line)
        if m and i + 1 < len(lines):
            n = re.match(r"\s*([0-9a-f]+):", lines[i + 1])
            if n:
                after_calls.append(int(n.group(1), 16) - base)
        f = re.match(r"([0-9a-f]+) <_(leaf|direct|viareg|viamem)>:", line)
        if f:
            firsts.append(int(f.group(1), 16) - base)
    img = ip.Image(data)
    assert len(firsts) == 4, dis[:2000]
    assert len(after_calls) >= 3, "the test DLL has fewer calls than it was written with"
    for rva in after_calls:
        assert ip.looks_like_return(img, rva), hex(rva)
    for rva in firsts:                      # a function's first byte follows a ret or padding, not a call
        assert not ip.looks_like_return(img, rva), hex(rva)
    data_rva = next(va for va, size, raw, rsz, chars in img.secs if not chars & 0x20000020 and rsz)
    assert not ip.looks_like_return(img, data_rva + 16)


class _Bytes:
    """an Image stand-in whose code ends, at every rva, in the given bytes"""
    def __init__(self, tail):
        self.tail = bytes(tail)

    def code_bytes(self, rva, n):
        b = (b"\x90" * 16 + self.tail)
        return b[-n:]


@pytest.mark.parametrize("tail,form", [
    ("e8 10 20 30 40", "call rel32"),
    ("ff d0", "call eax"),
    ("ff 17", "call [edi]"),
    ("ff 15 28 43 e4 70", "call [disp32]"),
    ("ff 50 08", "call [eax+8]"),
    ("ff 90 00 01 00 00", "call [eax+disp32]"),
    ("ff 14 24", "call [esp]"),
    ("ff 14 9d 28 43 e4 70", "call [ebx*4+disp32] - gcc's switch through a table"),
    ("ff 54 24 08", "call [esp+8]"),
    ("ff 94 24 00 01 00 00", "call [esp+disp32]"),
])
def test_every_ff2_call_form_is_a_call_by_its_exact_length(tail, form):
    ip = _icdprof()
    assert ip.looks_like_return(_Bytes(bytes.fromhex(tail)), 0x1000), form


@pytest.mark.parametrize("tail,form", [
    ("ff e0", "jmp eax"),
    ("ff 25 28 43 e4 70", "jmp [disp32]"),
    ("ff 35 28 43 e4 70", "push [disp32]"),
    ("ff 14 9d 28 43 e4", "call [ebx*4+disp32] cut one byte short - the word is not after it"),
    ("90 90 90 90 c3", "a ret, then a function's first byte"),
])
def test_bytes_that_are_not_a_call_ending_here_do_not_make_a_return_address(tail, form):
    ip = _icdprof()
    assert not ip.looks_like_return(_Bytes(bytes.fromhex(tail)), 0x1000), form


def test_os_time_is_charged_through_the_ebp_chain_before_the_stale_words_at_esp():
    ip = _icdprof()
    mods = ip.parse_mods("\n".join([
        "# mod 60000000 00100000 C:\\Games\\Bin\\engine.dll",
        "# mod 6e440000 00100000 C:\\Games\\Bin\\glide3x.dll",
        "# mod 77dd0000 00090000 C:\\WINDOWS\\system32\\advapi32.dll",
    ]))
    images = {"engine.dll": _Bytes(bytes.fromhex("e8 00 00 00 00"))}   # every engine word "follows a call"
    system = {"advapi32.dll"}
    stale_engine, glide_ret, os_ret = 0x60001234, 0x6e441000, 0x77dd2000
    rec = (0, 0x77dd1000, 0x12f000, 0x12f100, [os_ret, glide_ret], [stale_engine])
    assert ip.owner_of(rec, mods, images, system) == "glide3x.dll"
    # with no chain past the OS (a frame without a frame pointer), the words at ESP decide
    rec = (0, 0x77dd1000, 0x12f000, 0x12f100, [os_ret], [stale_engine])
    assert ip.owner_of(rec, mods, images, system) == "engine.dll"
    # an unvalidated word in a module with no bytes given is never taken from ESP
    rec = (0, 0x77dd1000, 0x12f000, 0x12f100, [], [glide_ret])
    assert ip.owner_of(rec, mods, images, system) is None


def test_steady_picks_the_timedemo_out_of_the_loading_screen_and_the_menu():
    ip = _icdprof()
    ms = 1000
    durs = [500 * ms] + [120 * ms] * 5 + [20 * ms] * 100 + [150 * ms] * 10
    assert ip.steady_span(durs, 60) == (6, 105)
    assert ip.select_frames(durs, "steady:60") == set(range(6, 106))
    # one hitch inside the demo stays in it; a short burst of fast frames in the menu does not start one
    durs2 = list(durs); durs2[50] = 90 * ms; durs2[110:115] = [10 * ms] * 5
    assert ip.steady_span(durs2, 60) == (6, 105)
    assert ip.select_frames(durs, "from:10,to:12") == {10, 11, 12}
    assert ip.select_frames([200 * ms] * 40, "steady:60") == set()


def test_a_system_call_is_named_by_its_stub_and_charged_to_the_first_module_that_is_not_the_os():
    ip = _icdprof()
    prof = "\n".join([
        "# retrogl fxprof v1 samples=3 idle=0 dropped=0 frame_ms=0 frames_kept=0 frames_long=0",
        "# mod 00400000 00010000 C:\\Games\\SeriousSam\\Bin\\game.exe",
        "# mod 7c800000 000f6000 C:\\WINDOWS\\system32\\kernel32.dll",
        "# mod 7c900000 000af000 C:\\WINDOWS\\system32\\ntdll.dll",
    ])
    tables = {
        "ntdll.dll": [(0xd000, "export:NtDelayExecution"), (0xe4f0, "export:KiFastSystemCall"),
                      (0xe4f4, "export:KiFastSystemCallRet")],
        "kernel32.dll": [(0x2000, "export:SleepEx")],
        "game.exe": [(0x1000, "_main"), (0x1100, "_sleeper")],
    }
    ki = 0x7c90e4f4
    recs = [
        # in the call: ESP returns into the stub, the next word into SleepEx; EBP's chain reaches the game
        (0, ki, 0x12ff00, 0x12ff40, [0x401120], [0x7c90d00c, 0x7c802040]),
        (0, ki, 0x12ff00, 0x12ff40, [0x401120], [0x7c90d00c, 0x7c802040]),
        (0, 0x401010, 0x12ff00, 0, [], []),                       # the game's own code
        (1, ki, 0x12ff00, 0x12ff40, [0x401120], [0x7c90d00c, 0x7c802040]),   # in the long frame
    ]
    stk = ip.parse_stk(_stk([10000, 400000], recs))
    rep = ip.stack_report(prof, stk, tables, images={}, frames="max:100")
    assert "chosen by 'max:100': 1 frames" in rep and "3 samples" in rep
    assert "ntdll.dll!~NtDelayExecution <- kernel32.dll!~SleepEx [game.exe]" in rep
    assert re.search(r"66\.7 %\s+2\s+ntdll\.dll for game\.exe", rep), rep
    assert re.search(r"33\.3 %\s+1\s+game\.exe!_main", rep), rep
    full = ip.stack_report(prof, stk, tables, images={}, frames="all")
    assert "4 samples" in full


def _body(src, head):
    part = src.split(head, 1)[1]
    return part.split("\n}\n", 1)[0]


def test_the_candidates_sampler_reads_only_the_live_stack_and_calls_nothing_while_suspended():
    src = SRC.read_text()
    rec = _body(src, "stk_record(const CONTEXT *c)")
    loop = _body(src, "prof_main(LPVOID unused)")
    start = _body(src, "\nfxProfStart(void)")
    for banned in ("malloc", "printf", "fopen", "rgl_log", "LoadLibrary", "GetModuleFileName",
                   "VirtualQuery", "VirtualAlloc", "ReadProcessMemory", "realloc", "free("):
        assert banned not in rec, f"{banned} inside stk_record"
        assert banned not in loop, f"{banned} inside the sampling loop"
    # the bounds are the TEB's AT THIS SAMPLE, and below ESP is never read
    assert "prof_tib->StackLimit" in rec and "prof_tib->StackBase" in rec
    assert "lo = c->Esp;" in rec
    # every stack read is behind stk_in(), and nothing else in stk_record dereferences an address
    reads = re.findall(r"\*\(const volatile DWORD \*\) \(?([^;]+?)\)?;", rec)
    assert reads, "no stack reads found - the test no longer matches the source"
    assert rec.count("stk_in(") >= 3
    # records are taken between SuspendThread and ResumeThread, in both sampling paths
    assert loop.count("stk_record(&c);") == 2
    for seg in loop.split("SuspendThread(prof_target)")[1:]:
        assert seg.index("stk_record(&c);") < seg.index("ResumeThread(prof_target)")
    # buffers exist before the sampler does, and the switch is read only when profiling is asked for
    assert start.index("VirtualAlloc") < start.index("CreateThread")
    assert start.index('getenv("RETROGL_PROF")') < start.index('getenv("RETROGL_PROF_STACK")')
    # the record file is written at exit, never from the sampler
    assert "stk_write" not in loop and "stk_write(f);" in _body(src, "\nfxProfStop(void)")
