"""mglx step C's cost tools (voodoo-cleanroom/minigl/tools, TASK B 2026-12-23; plan section 3.3
and the WP8 review's F7: "measure on the P54C before more asm").

* pkttime.exe (tools/pkttime) runs mglx's own emitter bodies - the C body and the x87 bodies,
  per layout - over Quake II demo1's recorded step C batches into memory through a fake
  transport, timed with RDTSC. Checked here, building it with build.sh: it links the very
  objects of the DLL (emit_pkt.c, emit_x87.S, xform.c: every function the same instructions as
  in mglx.dll.full), it is P54C code (audit.py's instruction check), it is a Windows 4.0
  console program whose imports are exactly the pinned set (no msvcrt, no TLS, no
  GetModuleHandleA or GetProcAddress: emit_pkt.c's lookups go to pkttime's fake transport),
  and its report's format is the one pktcost.py parses (the format strings are read from
  pkttime.c).
* pktcost.py: the layouts and the body each gets, the frame count of the mix, the report
  parser, the labels (a report from any CPU but family 5 says NOT A P54C), and the cost and
  its decision rule, both ways.
* p5model.py: pairing, the displacement-plus-immediate rule, AGI (and none on a register the
  call never wrote), FXCH after an FADD, FDIV blocking only x87 work, the FIFO's two write
  buffers, and the BTB carried from call to call.
* tools/pkttime/run243.py, the .243 plan (c), against a fake agent: without --go it contacts
  nothing; with it, a deployhold around the whole run (released when it refuses), WINLIST and
  PROCLIST read first, a TIMER9X.EXE or a #32770 dialog stops it before anything is uploaded
  or killed, no EXEC ever, a LAUNCH line under 127 characters, files read with DOWNLOAD.
* opt-in, MGLX_PKTTIME_OUT=<a finished tools/pkttime/wine.sh folder>: its reports parse, the
  check says PASS, and the P5 run's bodies are the ones pktcost.py says each layout gets.

Every check asserts the right value AND refuses the value a bug would give.
"""
import asyncio
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MGL = ROOT / "voodoo-cleanroom" / "minigl"
TOOLS = MGL / "tools"
PT = TOOLS / "pkttime"
CROSS = os.environ.get("CROSS", "i686-w64-mingw32-")


def load(name, path):
    """a tree's script, imported without writing a __pycache__ into the tree (test_minigl_build.py
    checks minigl/ has none)"""
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = old
    return m


pktcost = load("pktcost", TOOLS / "pktcost.py")
p5model = load("p5model", TOOLS / "p5model.py")
run243 = load("run243", PT / "run243.py")
audit = load("mglx_audit", MGL / "audit.py")


# ---- the layouts --------------------------------------------------------------------------
def test_the_layouts_of_demo1_and_their_bodies():
    w = pktcost.words_of
    assert w(0x0000bc00) == ["X", "Y", "R", "G", "B", "A", "Z", "Wb", "S0", "T0"]   # unpacked
    assert w(0x1000bc00) == ["X", "Y", "ARGB", "Z", "Wb", "S0", "T0"]              # its packed twin
    assert w(0x0002b800) == ["X", "Y", "A", "Z", "Wb", "S0", "T0", "S1", "T1"]
    assert w(0x0000a000) == ["X", "Y", "Wb", "S0", "T0"]
    assert w(0x10000400) == ["X", "Y", "RGB"]
    # the asm takes 7 and 9 words with one colour word: not the unpacked 10-word layout
    assert pktcost.asm_body(0x0000bc00) == "c"
    assert pktcost.asm_body(0x1000bc00) == "x87"
    assert pktcost.asm_body(0x0002b800) == "x87"
    assert pktcost.asm_body(0x0000b800) == "x87"
    assert pktcost.asm_body(0x0000a000) == "c"
    assert pktcost.packed_twin(0x0000bc00) == 0x1000bc00
    assert pktcost.packed_twin(0x0002b800) == 0x0002b800       # no RGB: nothing to pack
    assert pktcost.body_of("UC", 0x0002b800) == "c" and pktcost.body_of("UA", 0x0002b800) == "x87"


def test_the_mix_counts_whole_frames_only(tmp_path):
    log = tmp_path / "g2rec.log"
    log.write_text("# g2rec 1\n"
                   "@pkt3 hdr=0x1 cmd=start k=4 words=10 pmask=0x0000bc00 pc=0 fan=1\n"
                   "@swap 1 interval=1\n"
                   "@pkt3 hdr=0x1 cmd=start k=3 words=10 pmask=0x0000bc00 pc=0 fan=0\n"
                   "@pkt3 hdr=0x1 cmd=tris k=6 words=9 pmask=0x0002b800 pc=0\n"
                   "@pkt3 hdr=0x1 cmd=cont k=1 words=10 pmask=0x0000bc00 pc=0\n"
                   "@swap 2 interval=1\n"
                   "@pkt3 hdr=0x1 cmd=tris k=3 words=5 pmask=0x0000a000 pc=0\n")   # shutdown: no frame
    m = pktcost.mix(str(log), from_frame=1)
    assert m["frames"] == 2 and m["last_swap"] == 2
    lay = {r["pmask"]: r for r in m["layouts"]}
    assert set(lay) == {"0x0000bc00", "0x0002b800"}             # the packet after the last swap is out
    assert lay["0x0000bc00"]["vertices"] == 8 and lay["0x0000bc00"]["per_frame"]["vertices"] == 4.0
    assert lay["0x0000bc00"]["fifo_words"] == 3 + 80 and lay["0x0000bc00"]["per_frame"]["start"] == 1.0
    assert lay["0x0002b800"]["body"] == "x87" and lay["0x0000bc00"]["body"] == "c"
    assert m["per_frame"]["vertices"] == 7.0
    assert pktcost.mix(str(log), from_frame=2)["frames"] == 1
    bad = tmp_path / "bad.log"
    bad.write_text("@pkt3 hdr=0x1 cmd=tris k=3 words=7 pmask=0x0000bc00 pc=0\n@swap 1 x\n")
    with pytest.raises(SystemExit):                              # the mask names 10 words, not 7
        pktcost.mix(str(bad))


# ---- the report: pkttime.c's own format strings ------------------------------------------
def c_format(src, head):
    """the format string of the rp("<head>..." call in pkttime.c: its adjacent literals joined"""
    i = src.index('rp("' + head) + 3
    out = ""
    while True:
        m = re.match(r'\s*"((?:[^"\\]|\\.)*)"', src[i:])
        if not m:
            return out
        out += m.group(1)
        i += m.end()


def synthetic_report(family=5, model=2, verdict="PASS"):
    src = (PT / "pkttime.c").read_text()
    head = c_format(src, "pkttime 1 mode=") % ("time", "C:\\PKTTIME\\DEMO1.PKR", "c03e7529+", 300, 703,
                                                19160, 722, 5)
    cpu = c_format(src, "cpu vendor=") % ("GenuineIntel", family, model, 12, 0x52c, 40)
    lay = c_format(src, "layout %s pmask=")
    rows = []
    for p, pm, words, verts, clk in (("UA", 0x0000bc00, 10, 70259, 47000000), ("UA", 0x0002b800, 9, 14482, 7400000),
                                     ("UC", 0x0000bc00, 10, 70259, 47100000), ("PA", 0x1000bc00, 7, 70259, 36000000),
                                     ("PC", 0x1000bc00, 7, 70259, 46000000), ("PA", 0x0000b800, 7, 0, 3000)):
        rows.append(lay % (p, pm, words, 100, 10, verts, 7, verts * words, 3, str(clk), str(clk + 99),
                           "%.1f" % (clk / verts) if verts else "-", "%.1f" % (clk / 100)))
    check = c_format(src, "check recorded_ret_mismatch=") % (0, 0, 0, 0, 0, 0, -1, verdict)
    return "\r\n".join([head, cpu, "log pkt: step C - transport ABI 1"] + rows + [check, "END"]) + "\r\n"


def test_the_report_parses_as_pkttime_writes_it():
    r = pktcost.pkttime_report(synthetic_report())
    assert r["end"] and r["check"]["verdict"] == "PASS"
    assert r["cpu"]["family"] == "5" and r["cpu"]["signature"] == "0x0000052c"
    assert r["head"]["mode"] == "time" and r["head"]["reps"] == "5"
    assert len(r["rows"]) == 6                         # every layout line, the zero-vertex one too
    ua = [x for x in r["rows"] if x["pass"] == "UA" and x["pmask"] == "0x0000bc00"][0]
    assert ua["vertices"] == 70259 and ua["clocks"] == 47000000 and ua["body"] == "c"
    assert abs(ua["per_vertex_all_in"] - 47000000 / 70259) < 1e-6
    z = [x for x in r["rows"] if x["vertices"] == 0][0]
    assert z["per_vertex_all_in"] is None
    # a report cut short has no END and is not taken for a whole one
    assert not pktcost.pkttime_report(synthetic_report().split("check ")[0])["end"]


def test_the_rates_say_whose_clocks_they_are():
    p54c = pktcost.pkttime_report(synthetic_report(5, 2))
    rt, lab = pktcost.rates(p54c)
    assert lab == "tsc on GenuineIntel family 5 model 2" and "NOT" not in lab
    assert rt[("UA", "0x0000bc00")][0] == pytest.approx(47000000 / 70259)
    host = pktcost.pkttime_report(synthetic_report(6, 198))
    assert "NOT A P54C" in pktcost.rates(host)[1]


def mix_for(vertices):
    return {"layouts": [
        {"pmask": "0x0000bc00", "words": 10, "packed_twin": "0x1000bc00", "twin_words": 7,
         "per_frame": {"vertices": float(vertices)}},
        {"pmask": "0x0002b800", "words": 9, "packed_twin": "0x0002b800", "twin_words": 9,
         "per_frame": {"vertices": 800.0}}]}


RT = {("UA", "0x0000bc00"): (600.0, "t"), ("PA", "0x1000bc00"): (450.0, "t"),
      ("UC", "0x0000bc00"): (600.0, "t"), ("PC", "0x1000bc00"): (560.0, "t"),
      ("UA", "0x0002b800"): (500.0, "t"), ("UC", "0x0002b800"): (700.0, "t"),
      ("PA", "0x0002b800"): (500.0, "t")}


def test_the_cost_and_its_decision_both_ways():
    # gain a vertex = (UA - PA) - (1 - share)(UC - PC) - share x 3 words x TWIN_EXTRA
    g = pktcost.twin_gain(RT, "0x0000bc00", "0x1000bc00", 3, 0.5)
    assert g == pytest.approx(150 - 0.5 * 40 - 0.5 * 3 * pktcost.TWIN_EXTRA)
    small = pktcost.cost(mix_for(1000), RT, "t", 0.5)
    a = small["assumptions"]
    assert a["as_built"]["clocks_per_frame"] == pytest.approx(1000 * 600 + 800 * 500)
    assert a["c_all"]["clocks_per_frame"] == pytest.approx(1000 * 600 + 800 * 700)
    assert a["x87_all"]["clocks_per_frame"] == pytest.approx(1000 * (600 - g) + 800 * 500)
    assert small["gain_x87_over_as_built"] == pytest.approx(1000 * g)
    assert small["gain_share_of_ref_frame"] < pktcost.GAIN_SHARE and not small["pays"]
    big = pktcost.cost(mix_for(2000), RT, "t", 0.5)
    assert big["gain_share_of_ref_frame"] >= pktcost.GAIN_SHARE and big["pays"]
    # no share (no trace of which batches the asm takes): no estimate, and so no "pays"
    none = pktcost.cost(mix_for(2000), RT, "t", None)
    assert none["gain_x87_over_as_built"] == 0 and not none["pays"]
    assert "does not pay" in pktcost.cost_text(none) and "PAYS" in pktcost.cost_text(big)


# ---- the P5 model --------------------------------------------------------------------------
def prog(items, base=0x401000):
    lines = ["%08x <_f>:" % base]
    a, addrs = base, []
    for raw, text in items:
        b = bytes.fromhex(raw.replace(" ", ""))
        lines.append("  %x:\t%s\t%s" % (a, "".join("%02x " % x for x in b), text))
        addrs.append(a)
        a += len(b)
    return p5model.load_disasm("\n".join(lines) + "\n"), addrs


def clocks(items, fifo=None):
    ins, a = prog(items)
    c, st, _ = p5model.Model(ins, fifo).run(a)
    return c, st


MOV_EAX = ("b8 01 00 00 00", "mov    eax,0x1")
MOV_EBX = ("bb 02 00 00 00", "mov    ebx,0x2")
FLD = ("d9 06", "fld    DWORD PTR [esi]")


def test_p5_pairing():
    c, st = clocks([MOV_EAX, MOV_EBX])
    assert c == 1.0 and st["pairs"] == 1 and st["instructions"] == 2
    assert clocks([MOV_EAX, ("83 c0 01", "add    eax,0x1")])[0] == 2.0           # RAW: no pair
    # a displacement with an immediate does not pair; the same store without one does
    assert clocks([("c7 46 04 00 00 00 00", "mov    DWORD PTR [esi+0x4],0x0"), MOV_EBX])[0] == 2.0
    assert clocks([("c7 06 00 00 00 00", "mov    DWORD PTR [esi],0x0"), MOV_EBX])[0] == 1.0


def test_p5_agi_only_after_a_write():
    c, st = clocks([("89 c6", "mov    esi,eax"), ("8b 1e", "mov    ebx,DWORD PTR [esi]")])
    assert c == 3.0 and st["agi"] == 1
    c, st = clocks([("89 c7", "mov    edi,eax"), ("8b 1e", "mov    ebx,DWORD PTR [esi]")])
    assert c == 1.0 and not st.get("agi")          # ESI not written in this call: no AGI, pairs


def test_p5_fxch_and_fdiv():
    c, st = clocks([FLD, FLD, ("d8 c1", "fadd   st,st(1)"), ("d9 c9", "fxch   st(1)")])
    assert c == 3.0 and st["pairs"] == 1           # FXCH after FADD: free
    c, st = clocks([FLD, FLD, ("d9 17", "fst    DWORD PTR [edi]"), ("d9 c9", "fxch   st(1)")])
    assert c == 6.0 and not st.get("pairs") and st["fpstall"] == 1   # not after FST, which waits
    c, st = clocks([FLD, FLD, ("d8 f1", "fdiv   st,st(1)"), FLD])
    assert c == 22.0 and st["fpstall"] == 18       # x87 waits for the divide's 19 clocks
    c, st = clocks([FLD, FLD, ("d8 f1", "fdiv   st,st(1)"), MOV_EAX])
    assert c == 4.0                                # integer work goes on


def test_p5_fifo_write_buffers():
    st3 = [("89 07", "mov    DWORD PTR [edi],eax")] * 3
    c, st = clocks(st3, fifo=lambda i: i.store)
    assert c == pytest.approx(8.56) and st["bus"] == pytest.approx(6.56) and st["fifo_stores"] == 3
    assert clocks(st3)[0] == 2.0                   # not FIFO stores: no wait


def test_p5_btb_carries_from_call_to_call():
    ins, a = prog([("49", "dec    ecx"), ("75 fd", "jne    0x401000 <_f>"), ("c3", "ret")])
    m = p5model.Model(ins)
    loop = [a[k] for k in (0, 1, 0, 1, 0, 1, 2)]
    c1, s1, _ = m.run(loop)
    c2, s2, _ = m.run(loop)
    assert (c1, s1["mispredicts"]) == (13.0, 2)    # first taken (not in the BTB) and the exit
    assert (c2, s2["mispredicts"]) == (9.0, 1)     # the second call finds it: the exit only


# ---- run243.py: the .243 plan (c), against a fake agent ------------------------------------
class FakeAgent:
    def __init__(self, procs=(), windows=(), done=True):
        self.cmds, self.files, self.closed = [], {}, 0
        self.procs, self.windows, self.done = list(procs), list(windows), done

    async def command_text(self, cmd):
        self.cmds.append(cmd)
        verb = cmd.split()[0]
        if verb == "WINLIST":
            return json.dumps({"windows": self.windows})
        if verb == "PROCLIST":
            return json.dumps([{"name": n, "pid": 4} for n in ["KERNEL32.DLL", "EXPLORER.EXE"] + self.procs])
        if verb == "DIRLIST":
            return json.dumps([{"name": n, "size": len(b)} for n, b in self.files.items()])
        return "OK"

    async def send_command(self, cmd, binary_payload=None):
        self.cmds.append(cmd)
        self.files[cmd.split("\\")[-1]] = binary_payload
        return 0, b"OK"

    async def command_binary(self, cmd):
        self.cmds.append(cmd)
        name = cmd.split("\\")[-1]
        if name == "DONE.TXT" and not self.done:
            raise RuntimeError("no such file")
        if name == "TIME.TXT":
            return synthetic_report().encode()
        return b"done\r\n"

    async def close(self):
        self.closed += 1


def fake_out(tmp_path):
    (tmp_path / "pkttime.exe").write_bytes(b"MZ" + b"\0" * 100)
    (tmp_path / "demo1.pktrec").write_bytes(b"\1" * 1234)
    return str(tmp_path)


def drive(out, agent):
    holds, waits = [], []

    async def connect(host):
        return agent

    async def sleep(s):
        waits.append(s)

    def hold(what, host):
        holds.append((what, host))
    ok = None
    err = None
    try:
        ok = asyncio.run(run243.run(out, "192.168.1.243", 5, 150, connect, hold, sleep, log=lambda *a: None))
    except run243.Refused as e:
        err = str(e)
    return ok, err, holds, waits


def test_run243_dry_run_contacts_nothing(tmp_path, capsys):
    assert run243.main([fake_out(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "nothing contacted" in out and "deployhold" in out and "LAUNCH C:\\PKTTIME\\RUN.BAT" in out
    assert len(run243.launch_line()) < 127
    assert run243.main([str(tmp_path / "missing")]) == 2


def test_run243_runs_the_plan_and_never_execs(tmp_path):
    out = fake_out(tmp_path)
    ag = FakeAgent()
    ok, err, holds, waits = drive(out, ag)
    assert err is None and ok is True                      # a family 5 report, PASS, END
    assert holds == [("hold", "192.168.1.243"), ("release", "192.168.1.243")]
    verbs = [c.split()[0] for c in ag.cmds]
    assert "EXEC" not in verbs and "PROCKILL" not in verbs and "REBOOT" not in verbs
    assert verbs[:3] == ["PING", "WINLIST", "PROCLIST"]
    assert verbs.index("LAUNCH") > verbs.index("DIRLIST") > max(i for i, v in enumerate(verbs) if v == "UPLOAD")
    assert [c for c in ag.cmds if c.startswith("LAUNCH")] == ["LAUNCH C:\\PKTTIME\\RUN.BAT"]
    assert waits[0] == 150 and ag.closed == 2              # closed before the wait, and after
    bat = ag.files["RUN.BAT"].decode()
    assert "\r\n" in bat and bat.rstrip().endswith("cls") and "PKTTIME.EXE time DEMO1.PKR TIME.TXT 5" in bat
    assert all(len(ln) < 127 for ln in bat.splitlines())
    assert (tmp_path / "243_time.txt").read_text().startswith("pkttime 1 mode=time")
    deletes = [c for c in ag.cmds if c.startswith("DELETE")]
    assert len(deletes) == 6


def test_run243_refuses_a_timer9x_or_a_dialog_and_touches_nothing(tmp_path):
    out = fake_out(tmp_path)
    for ag, word in ((FakeAgent(procs=["C:\\V2\\TIMER9X.EXE"]), "timer9x.exe"),
                     (FakeAgent(windows=[{"class": "#32770", "title": "Quake 2", "pid": 9}]), "#32770")):
        ok, err, holds, _ = drive(out, ag)
        assert err and word in err
        assert holds == [("hold", "192.168.1.243"), ("release", "192.168.1.243")]   # released anyway
        assert not any(c.split()[0] in ("UPLOAD", "LAUNCH", "PROCKILL", "EXEC", "DELETE") for c in ag.cmds)
    # a report from the host's CPU is not a P54C result
    ag = FakeAgent()

    async def host_report(cmd):
        ag.cmds.append(cmd)
        return synthetic_report(6, 198).encode() if cmd.endswith("TIME.TXT") else b"done"
    ag.command_binary = host_report
    ok, err, _, _ = drive(out, ag)
    assert err is None and ok is False


# ---- the build: pkttime.exe from the DLL's own objects ---------------------------------------
def tool(name):
    return shutil.which(CROSS + name)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not (tool("gcc") and tool("objdump") and tool("nm") and shutil.which("make")):
        pytest.skip("no %sgcc/objdump/nm or make here - pkttime's build NOT checked" % CROSS)
    d = tmp_path_factory.mktemp("pkttime")
    r = subprocess.run(["sh", str(PT / "build.sh"), str(d)], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    return d


def objdump(*args):
    return subprocess.run([tool("objdump"), *args], capture_output=True, text=True, check=True).stdout


HEX = re.compile(r"0x[0-9a-f]+")


def functions(path, names):
    """({name: [instruction text, branch and call targets as <symbol+offset>]}, (lo, hi): the
    image's address range) for the named functions in an objdump -d"""
    p = objdump("-p", str(path))
    lo = audit.parse_pe_header(p)["image_base"]
    hi = lo + int(re.search(r"^SizeOfImage\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    out, cur = {}, None
    for ln in objdump("-d", "-M", "intel", "--insn-width=16", str(path)).splitlines():
        m = re.match(r"^[0-9a-f]+ <(.+)>:$", ln)
        if m:
            cur = m.group(1) if m.group(1) in names else None
            if cur:
                out[cur] = []
            continue
        m = re.match(r"^\s*[0-9a-f]+:\t(?:[0-9a-f]{2} )+\s*\t(.*)$", ln)
        if m and cur:
            t = m.group(1).split("#")[0].strip()
            out[cur].append(re.sub(r"\b(?:0x)?[0-9a-f]+ <([^>]+)>", r"<\1>", t))
    return out, (lo, hi)


def same_code(a, ra, b, rb):
    """the two instruction lists are the same code: equal text, except that a number may differ
    where it is an address in each image (a relocated pointer: a string, a table, the IAT)"""
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x == y:
            continue
        hx, hy = HEX.findall(x), HEX.findall(y)
        if HEX.sub("N", x) != HEX.sub("N", y) or len(hx) != len(hy):
            return False
        for u, v in zip(hx, hy):
            if u != v and not (ra[0] <= int(u, 16) < ra[1] and rb[0] <= int(v, 16) < rb[1]):
                return False
    return True


def defined(obj):
    r = subprocess.run([tool("nm"), "--defined-only", str(obj)], capture_output=True, text=True, check=True)
    return {ln.split()[2] for ln in r.stdout.splitlines() if len(ln.split()) == 3 and ln.split()[1] in "Tt"
            and not ln.split()[2].startswith(".")}


def test_pkttime_runs_the_bodies_the_dll_links(built):
    obj = built / "mglx" / "obj"
    names = set()
    for o in ("emit_pkt.c.o", "emit_x87.S.o", "xform.c.o"):
        names |= defined(obj / o)
    for must in ("_mgl_emit_pkt", "_pk_body_c", "_pk_put", "_mgl_pkt_x87_7", "_mgl_pkt_x87_9", "_mgl_xform"):
        assert must in names
    exe, rexe = functions(built / "pkttime.full.exe", names)
    dll, rdll = functions(built / "mglx" / "mglx.dll.full", names)
    assert set(exe) == names and set(dll) == names
    differ = [n for n in sorted(names) if not same_code(exe[n], rexe, dll[n], rdll)]
    assert not differ, "functions that differ between pkttime and mglx.dll: %s" % differ
    assert sum(len(v) for v in exe.values()) > 1500       # not an empty comparison
    # the comparison sees a change: a constant, a register, a branch target
    for k, (old, new) in enumerate((("0x400008", "0x400009"), ("eax", "ebx"), ("+0x", "+0x1"))):
        f = [n for n in sorted(names) if any(old in t for t in exe[n])][0]
        i = [j for j, t in enumerate(exe[f]) if old in t][0]
        bent = list(exe[f])
        bent[i] = bent[i].replace(old, new, 1)
        assert not same_code(bent, rexe, dll[f], rdll), (old, f, exe[f][i])


PINNED = {
    "KERNEL32.DLL": {"CloseHandle", "ContinueDebugEvent", "CreateFileA", "CreateProcessA", "ExitProcess",
                     "GetCommandLineA", "GetEnvironmentVariableA", "GetFileSize", "GetLastError",
                     "GetModuleFileNameA", "GetProcessHeap", "GetStdHandle", "GetThreadContext", "GetTickCount",
                     "HeapAlloc", "HeapFree", "ReadFile", "ReadProcessMemory", "SetEnvironmentVariableA",
                     "SetThreadContext", "TerminateProcess", "WaitForDebugEvent", "WriteFile"},
    "USER32.DLL": {"wsprintfA", "wvsprintfA"},
}


def test_pkttime_is_a_p54c_win95_console_program(built):
    full, exe = built / "pkttime.full.exe", built / "pkttime.exe"
    assert audit.cpu_findings(audit.parse_disasm(objdump("-d", str(full)))) == []
    p = objdump("-p", str(exe))
    imps, by_ord = audit.parse_imports(p)
    assert {k: set(v) for k, v in imps.items()} == PINNED and not by_ord
    assert not {"GetModuleHandleA", "GetProcAddress", "LoadLibraryA"} & set(imps.get("KERNEL32.DLL", ()))
    hdr = audit.parse_pe_header(p)
    assert (hdr["subsystem_major"], hdr["subsystem_minor"], hdr["os_major"]) == (4, 0, 4)
    assert not hdr["tls_rva"]
    assert re.search(r"^Subsystem\s+0+3\s", p, re.M)          # console
    syms = subprocess.run([tool("nm"), str(full)], capture_output=True, text=True, check=True).stdout
    assert not [s for s in audit.BAD_SYMBOLS if re.search(r"\s%s$" % re.escape(s), syms, re.M)]
    txt = (built / "build.txt").read_text()
    assert re.search(r"^pkttime [0-9a-f]{32} ", txt, re.M) and "-march=pentium" in txt and "-mno-mmx" in txt
    # the stripped exe is the .full one without its symbols: the same code
    assert exe.stat().st_size < full.stat().st_size


# ---- opt-in: a finished Wine run -----------------------------------------------------------
def wine_out():
    d = os.environ.get("MGLX_PKTTIME_OUT")
    if not d:
        pytest.skip("MGLX_PKTTIME_OUT not set (a tools/pkttime/wine.sh folder) - the Wine run NOT checked")
    return Path(d)


def test_a_wine_run_reports_what_pktcost_reads():
    d = wine_out()
    for name in ("check.txt", "time.txt"):
        r = pktcost.pkttime_report((d / name).read_text(errors="replace"))
        assert r["end"] and r["check"]["verdict"] == "PASS", name
        assert {x["pass"] for x in r["rows"]} == set(pktcost.PASSES)
        assert "NOT A P54C" in pktcost.rates(r)[1] or r["cpu"]["family"] == "5"
    p5 = d / "p5.json"
    if p5.exists():
        rows = json.loads(p5.read_text())["rows"]
        for x in rows:
            ran_x87 = any(f.startswith("_mgl_pkt_x87") for f, _ in x["funcs"])
            if x["pass"] in ("UA", "PA") and x["vertices"]:
                assert ran_x87 == (x["body"] == "x87"), (x["pass"], x["pmask"])
            if x["pass"] in ("UC", "PC"):
                assert not ran_x87, (x["pass"], x["pmask"])
