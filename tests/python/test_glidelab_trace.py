"""glidelab --trace N and glidelab_run.py --trace / --collect (2026-09-27).

Three AA configurations froze .124 inside Glide calls (grSstWinOpen for cfg 7
and cfg 1, grLfbReadRegion for cfg 3); glidelab's flushed step log named the
CALL each time and nothing could say which step inside it. Our h5 Glide's
AA-TRACE (fork voidsstr/retro3dfx-glide, FX_GLIDE_TRACE) writes those steps,
each flushed to the disk first. These tests pin the plumbing that turns it on
and brings the file home:

- glidelab.c: --trace 0..2 only (refused before anything switches), the
  Glide settings made where Glide reads them (glide_env, before LoadLibrary),
  the file named after glidelab's own log (<log>.trace), the splash plugin
  off for AA configurations only (a mirror of Glide's own table), a path too
  long for the environment refused rather than truncated, and "trace":N in
  the RESULT so a traced run is never read as a benchmark;
- glidelab_run.py: the old trace deleted before the session and DOWNLOADed
  after it (after the cleanup, when the session had to be reaped), saved in
  the repo tree next to the step log; a trace without its header is a
  "trace_error" that fails the run; an untraced run is exactly as before;
- --collect, for after the power cycle a wedge needs: three DOWNLOADs and
  registry READS - no gate, no upload, no launch, and no registry write
  unless --restore-cfg N is given (then only where an AA value was found,
  read back);
- (review 2026-09-27) the Glide on the box is identified (md5, and whether it
  carries RETRO3DFX_SLIAA_GUARD / RETRO3DFX_AA_TRACE) and an AA open is
  refused without the guard - by glidelab_run for an AA --cfg before
  anything is written or launched, and by glidelab.exe itself from
  GR_EXTENSION, for the configuration Glide will REALLY open (--cfg, or its
  environment/registry chain); the splash plugin is kept out of a traced AA
  open (FX_GLIDE_NO_PLUGIN, not only NO_SPLASH); --trace-cfg is the only way
  to the config-space dumps; an AA --cfg written to the registry is put
  back after the session.
- (2026-12-04) fill's textured and Z cases (--tex 0..2, --zt, --point) and
  --no2ppc: parsed outside O and refused before anything loads; d3dprobe
  perf --fill's checker, depth and combines in Glide's terms (helpers
  compiled and run); FX_GLIDE_2PPC set through glide_env before grGlideInit
  in every run - -1 with --no2ppc (3dfx's "off": 0 is "Glide decides"), 1
  pinned without - checked against Glide's own source; every RESULT says
  what was asked, and the host passes the options to the right sessions and
  fails one whose RESULT does not show them; every say() has an argument
  for every conversion. Its review: fill_quad drawn through a recording
  grDrawTriangle; the texture slot refusing a zero size BEFORE dividing by
  it (tex_align / tex_slot, run); --tex's value consumed by glidelab's argv
  loop, compiled and run; and lab_run's table of value-taking options checked
  against every lab's argv loop - and against glidelab's, run - since an
  option it did not know read its value as the mode and under-budgeted a
  `cycle` run's EXECW.

Nothing here touches the network: the agent is a fake.
"""
import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
TOOLS = KMD / "tools"
sys.path.insert(0, str(TOOLS))

import glidelab_run  # noqa: E402
import lab_run  # noqa: E402
import mode_sweep  # noqa: E402

GLIDELAB = (TOOLS / "glidelab.c").read_text()
LOG = r"C:\vcr\glidelab\fill.log"
TRACE = LOG + ".trace"
HEADER = b"=== glidetrace pid=1212 tick=5 level=2 file=C:\\vcr\\glidelab\\fill.log.trace\n"
GOOD_LOG = b'step: grSstWinOpen\nRESULT {"mode":"fill","ok":1,"opened_hz":85,"trace":2}\n'
UNTRACED_LOG = b'step: grSstWinOpen\nRESULT {"mode":"fill","ok":1,"opened_hz":85}\n'

CR = REPO / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
GPCI = next((p / "build/retro3dfx-glide/glide3x/h5/glide3/src/gpci.c" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide/glide3x/h5/glide3/src/gpci.c").is_file()), None)


def _blank(text):
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _func(text, header):
    """Definition of the C function whose header line contains `header`."""
    s = text.index(header)
    b = _blank(text)
    o = b.index("{", s)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[s:i + 1]
    raise AssertionError(header)


# ---- glidelab.c ------------------------------------------------------------------


def test_glidelab_turns_the_trace_on_where_glide_reads_it_before_the_dll_loads():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    code = _blank(main)
    load = main.index("LoadLibraryA(O.dll)")
    # parsed, and a bad value refused before anything is loaded or switched
    assert "parse_trace(v, &O.trace)" in main
    assert main.index("if (bad_trace) {") < load
    assert re.search(r"if \(bad_trace\) \{[^}]*return 2;", code)
    # the file is named after glidelab's own log, and a path too long for
    # it is refused, not truncated
    assert '"%s.trace", g_logpath' in main
    # every Glide setting through glide_env (msvcrt's copy, which Glide's
    # getenv reads), all before the DLL loads
    for var in ("FX_GLIDE_TRACE_FILE", "FX_GLIDE_TRACE", "FX_GLIDE_NO_SPLASH", "FX_GLIDE_NO_PLUGIN",
                "FX_GLIDE_TRACE_CFG"):
        at = main.index(f'glide_env("{var}"')
        assert at < load, var
    assert "SetEnvironmentVariableA" not in code
    # the splash AND its plugin are turned off for an AA open only - the one
    # Glide will really open (effective_config), not only --cfg's
    ns = main.index('glide_env("FX_GLIDE_NO_SPLASH", "1")')
    assert "if (g_eff_aa) {" in main[ns - 60:ns]
    assert main.index('glide_env("FX_GLIDE_NO_PLUGIN", "1")') < main.index("}", ns)
    assert "aa_config(O.cfg)" not in code
    assert main.index("effective_config();") < main.index("if (O.trace > 0) {")
    # the config dumps only when asked, and never without a trace
    tc = main.index('glide_env("FX_GLIDE_TRACE_CFG", "1")')
    assert "if (O.trace_cfg)" in main[tc - 40:tc]
    assert re.search(r"if \(O\.trace_cfg && O\.trace <= 0\) \{[^}]*return 2;", code)
    # Glide appends: the old file goes first
    assert main.index("DeleteFileA(g_tracepath);") < main.index('glide_env("FX_GLIDE_TRACE_FILE"')
    # nothing of the trace happens without --trace
    blk = main[main.index("if (O.trace > 0) {"):load]
    assert "glide_env(\"FX_GLIDE_TRACE\"" in blk and "DeleteFileA" in blk


def test_a_glide_setting_too_long_for_the_environment_is_refused_not_truncated():
    env = _func(GLIDELAB, "static int glide_env(const char *name, const char *value)")
    assert "char kv[MAX_PATH + 64];" in env
    assert re.search(r"if \(n < 0 \|\| n >= \(int\)sizeof kv\) \{[^}]*return 0;", env)
    assert env.index("return 0;") < env.index("_putenv(kv);")
    assert "kv[sizeof kv - 1] = 0;" not in env                 # the old silent cut


def test_a_traced_result_says_so_and_the_step_log_says_whether_glide_wrote_it():
    tail = _func(GLIDELAB, "static const char *tail_json(void)")
    assert 'if (O.trace > 0)' in tail and ',\\"trace\\":%d' in tail
    chk = _func(GLIDELAB, "static void trace_check(const char *when)")
    assert "GetFileAttributesExA(g_tracepath" in chk and "MISSING" in chk
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    assert main.index('trace_check("after grSstWinOpen")') > main.index("ctx = open_board(hwnd, rescode, hzcode);\n        if (!ctx)")
    assert 'trace_check("after the cycles")' in main
    # the options struct grew at its END: `cycles` is still the 11th field
    m = re.search(r"\} O = \{([^}]*)\};", GLIDELAB)
    fields = [f.strip() for f in m.group(1).split(",")]
    assert len(fields) == 14 and fields[10] == "2" and fields[12] == "0" and fields[13] == "0"


def test_glidelab_aa_configs_are_glides_own():
    """aa_config() must name exactly the SSTH3_SLI_AA_CONFIGURATION values for
    which Glide's switch sets an AA sample count (fall-through included: case 1
    sets 2 samples and falls into case 0). Since the fork's SLIAA-GUARD
    (2026-09-27) gpci.c hands the setting to h5SliAaConfigEnv() in
    minihwc/h5sliaa.h, and the switch is read there."""
    listed = {int(x) for x in re.findall(r"cfg == (\d+)", _func(GLIDELAB, "static int aa_config(int cfg)"))}
    assert listed == {1, 3, 4, 6, 7, 8}
    if GPCI is None:
        pytest.skip("retro3dfx-glide clone absent - aa_config NOT checked against gpci.c")
    g = GPCI.read_text(encoding="latin-1")
    if 'h5SliAaConfigEnv(GLIDE_GETENV("SSTH3_SLI_AA_CONFIGURATION", 2L)' in g:
        hdr = (GPCI.parents[2] / "minihwc/h5sliaa.h").read_text(encoding="latin-1")
        body = _func(hdr, "h5SliAaConfigEnv(long cfg")
        sw = _blank(body[body.index("switch (cfg)"):])
    else:
        sw = g[g.index('switch(GLIDE_GETENV("SSTH3_SLI_AA_CONFIGURATION", 2L))'):]
        sw = _blank(sw[:sw.index("_GlideRoot.environment.outputBpp")])
    aa, pending = set(), set()
    for m in re.finditer(r"\bcase\s+(\d+)\s*:|aaSample\s*=\s*(\d+)|\bbreak\b|\bdefault\s*:", sw):
        if m.group(1):
            pending.add(int(m.group(1)))
        elif m.group(2):
            if int(m.group(2)) > 0:
                aa |= pending
        elif m.group(0) == "break":
            pending = set()
    assert aa == listed


def test_glidelab_trace_helpers_run():
    """parse_trace and aa_config, compiled from glidelab.c and run."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - the glidelab helpers were NOT run")
    import tempfile
    body = "\n".join((
        "#include <stdio.h>",
        "#define GLIDELAB_MAX_TRACE %d" % int(re.search(r"#define GLIDELAB_MAX_TRACE (\d+)", GLIDELAB).group(1)),
        _func(GLIDELAB, "static int aa_config(int cfg)"),
        _func(GLIDELAB, "static int parse_trace(const char *v, int *out)"),
        'int main(void) {',
        '  const char *in[] = {"0", "1", "2", "3", "9", "-1", "", "1x", "12", " 1", 0};',
        '  int i, v;',
        '  for (i = 0; in[i]; i++) { int ok; v = -7; ok = parse_trace(in[i], &v);',
        '                            printf("%s=%d:%d\\n", in[i], ok, v); }',
        '  for (i = -1; i <= 9; i++) printf("aa%d=%d\\n", i, aa_config(i));',
        '  printf("null=%d\\n", parse_trace(0, &v));',
        '  return 0; }'))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "h.c").write_text(body)
        r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(Path(d) / "h"), str(Path(d) / "h.c")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "h")], capture_output=True, text=True).stdout
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    for ok, lvl in (("0", 0), ("1", 1), ("2", 2)):
        assert got[ok] == f"1:{lvl}"
    for bad in ("3", "9", "-1", "", "1x", "12", " 1"):
        assert got[bad] == "0:-7", bad                      # refused, and nothing stored
    assert got["null"] == "0"
    assert {i for i in range(-1, 10) if got[f"aa{i}"] == "1"} == {1, 3, 4, 6, 7, 8}


# ---- glidelab_run.py --------------------------------------------------------------


class FakeBox:
    """v56k_bench.Box's interface; records every command in order. `files`
    maps a remote path to bytes, None (absent) or an exception to raise."""

    def __init__(self, files=None, execw=""):
        self.files = dict(files or {})
        self.execw = execw
        self.timeline = []

    async def cmd(self, command, timeout=60.0):
        self.timeline.append(command)
        if command == "PROCLIST":
            return 0, json.dumps([{"name": "explorer.exe", "pid": 1}])
        if command.startswith("EXECW"):
            if isinstance(self.execw, Exception):
                raise self.execw
            return 0, self.execw
        return 0, ""

    async def text(self, command, timeout=60.0):
        return (await self.cmd(command, timeout))[1]

    async def exec_(self, cmdline, timeout=90.0):
        return (await self.cmd(f"EXEC {cmdline}", timeout))[1]

    async def upload(self, remote, data):
        self.timeline.append(f"UPLOAD {remote}")

    async def download(self, remote):
        self.timeline.append(f"DOWNLOAD {remote}")
        v = self.files.get(remote)
        if isinstance(v, Exception):
            raise v
        return v

    def at(self, needle):
        return next(i for i, c in enumerate(self.timeline) if needle in c)


CLASS_KEY = glidelab_run.vb.GLIDE_KEY_TMPL.format(inst="0003")
HWPROFILE = json.dumps({"video_cards": [{"attached_to_desktop": True, "instance": "0003"}]})
BANSHEE = glidelab_run.GLIDE_SERVICE_KEYS[1]
GUARDED = b"MZ\0 PIXEXT COMBINE TEXFMT RETRO3DFX_PARTIALROW RETRO3DFX_SLIAA_GUARD RETRO3DFX_AA_TRACE \0"
UNGUARDED = b"MZ\0 PIXEXT COMBINE TEXFMT RETRO3DFX_PARTIALROW \0"


class RegBox(FakeBox):
    """FakeBox with a registry (REGREAD / REGWRITE on {(root, key): {name: data}})
    and HWPROFILE; text() raises like v56k_bench.Box on an error status."""

    def __init__(self, files=None, execw="", reg=None, write_fails=None):
        super().__init__(files, execw)
        self.reg = {k: dict(v) for k, v in (reg or {}).items()}
        self.write_fails = write_fails          # None, "silent", or an exception

    async def cmd(self, command, timeout=60.0):
        if command == "HWPROFILE":
            self.timeline.append(command)
            return 0, HWPROFILE
        if command.startswith("REGREAD "):
            self.timeline.append(command)
            _, root, key = command.split(" ", 2)
            if (root, key) not in self.reg:
                return 1, "cannot open key"
            return 0, json.dumps({"values": [{"name": n, "type": "REG_SZ", "data": d}
                                             for n, d in self.reg[(root, key)].items()]})
        if command.startswith("REGWRITE "):
            self.timeline.append(command)
            if isinstance(self.write_fails, Exception):
                raise self.write_fails
            _, root, rest = command.split(" ", 2)
            key, name, _typ, data = rest.rsplit(" ", 3)
            if self.write_fails != "silent":
                self.reg.setdefault((root, key), {})[name] = data
            return 0, "OK"
        return await super().cmd(command, timeout)

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise glidelab_run.vb.RetroProtocolError(out)
        return out


def _parsed(argv):
    """The Namespace glidelab_run.main() builds for argv, without running it."""
    got = {}

    def fake_run(coro):
        got["a"] = coro.cr_frame.f_locals["a"]
        coro.close()
        return 0

    with pytest.MonkeyPatch.context() as m:
        m.setattr(sys, "argv", ["glidelab_run.py"] + argv)
        m.setattr(glidelab_run.asyncio, "run", fake_run)
        with pytest.raises(SystemExit) as ex:
            glidelab_run.main()
    return got.get("a"), ex.value.code


def _args(tmp_path, *extra):
    a, code = _parsed(["h", "fill", "--res", "1024x768", "--refresh", "85",
                       "--save-dir", str(tmp_path / "saved")] + list(extra))
    assert code == 0
    return a


@pytest.fixture(autouse=True)
def _no_host_waits(monkeypatch):
    async def no_wait(*a, **k):
        return None
    monkeypatch.setattr(mode_sweep.asyncio, "sleep", no_wait)


def test_the_trace_level_is_bounded_before_anything_connects():
    a, code = _parsed(["h", "fill", "--trace", "3"])
    assert code == 2 and a is None                      # argparse refused it
    a, code = _parsed(["h", "fill", "--trace", "2"])
    assert code == 0 and a.trace == 2
    a, code = _parsed(["h", "fill"])
    assert code == 0 and a.trace == 0 and not a.collect
    # the host's levels are glidelab's
    assert max(glidelab_run.TRACE_LEVELS) == int(
        re.search(r"#define GLIDELAB_MAX_TRACE (\d+)", GLIDELAB).group(1))
    # and the file glidelab names is the one the host fetches
    assert glidelab_run.trace_path(LOG) == TRACE and '"%s.trace", g_logpath' in GLIDELAB


def test_a_traced_session_deletes_the_old_trace_first_and_brings_it_home(tmp_path):
    a = _args(tmp_path, "--trace", "2")
    trace = HEADER + b"100 winopen: fifo renderMode reg=00000000 val=00000000\n" \
                     b"101 executed: winopen: fifo renderMode reg=00000000 val=00000000\n"
    box = FakeBox({LOG: GOOD_LOG, TRACE: trace})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    execw = box.at("EXECW")
    assert "--trace 2" in box.timeline[execw]
    assert box.at(f'del /f /q "{TRACE}"') < execw < box.at(f"DOWNLOAD {TRACE}")
    assert "error" not in res and "trace_error" not in res
    assert res["trace"] == 2                            # glidelab's RESULT: the level
    t = res["trace_file"]
    assert t["header"] and t["lines"] == 3 and t["last"].startswith("101 executed: winopen")
    saved = Path(t["saved"])
    assert saved.read_bytes() == trace and saved.parent == tmp_path / "saved"
    assert Path(t["log_saved"]).read_bytes() == GOOD_LOG


def test_an_untraced_session_is_exactly_as_before(tmp_path):
    a = _args(tmp_path)
    box = FakeBox({LOG: UNTRACED_LOG})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert "trace" not in res and "trace_file" not in res and "error" not in res
    assert "--trace" not in box.timeline[box.at("EXECW")]
    assert not [c for c in box.timeline if ".trace" in c]
    assert not (tmp_path / "saved").exists()


@pytest.mark.parametrize("trace", (None, b"", b"a line that is not a trace\n", OSError("dropped")),
                         ids=("absent", "empty", "no-header", "download-raised"))
def test_a_trace_asked_for_and_not_produced_fails_the_run_without_a_reap(tmp_path, trace):
    a = _args(tmp_path, "--trace", "1")
    box = FakeBox({LOG: GOOD_LOG, TRACE: trace})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert res["trace_error"] and "error" not in res
    # the session itself was fine: no cleanup ran (one PROCLIST, pre-launch)
    assert box.timeline.count("PROCLIST") == 1 and "cleanup" not in res


def _main(monkeypatch, tmp_path, box, argv):
    a, code = _parsed(argv)
    assert code == 0
    (tmp_path / "out").mkdir(exist_ok=True)
    (tmp_path / "out" / "glidelab.exe").write_bytes(b"MZ")
    monkeypatch.setattr(glidelab_run, "KMD", tmp_path)
    monkeypatch.setattr(glidelab_run.vb, "Box", lambda ip: box)

    async def gate(b, a, modes):
        return {}, {}, None
    monkeypatch.setattr(glidelab_run, "gate", gate)
    monkeypatch.setattr(glidelab_run.ms, "rates", lambda calc, m: "")
    monkeypatch.setattr(glidelab_run.ms, "describe", lambda rng: "")
    return asyncio.run(glidelab_run.main_async(a))


def test_the_run_fails_when_its_trace_is_missing_and_passes_when_it_is_there(monkeypatch, tmp_path):
    argv = ["h", "fill", "--res", "1024x768", "--refresh", "85", "--trace", "1",
            "--save-dir", str(tmp_path / "s")]
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: GOOD_LOG, TRACE: None}), argv) == 1
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: GOOD_LOG, TRACE: HEADER}), argv) == 0
    # untraced, as before
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: UNTRACED_LOG}),
                 ["h", "fill", "--res", "1024x768", "--refresh", "85"]) == 0


def test_after_a_timed_out_session_the_trace_is_read_after_the_cleanup(tmp_path):
    """A session that outlived its EXECW may still be appending: the trace is
    DOWNLOADed after the reap, and a dead box's silence is reported, not
    fatal to the host."""
    a = _args(tmp_path, "--trace", "2")
    box = FakeBox({LOG: None, TRACE: HEADER + b"7 lfb read: scanline reg=00000100 val=00080000\n"},
                  execw=asyncio.TimeoutError("the host gave up"))
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert res["timed_out"] and res["cleanup"]
    procs = [i for i, c in enumerate(box.timeline) if c == "PROCLIST"]
    assert len(procs) >= 2 and box.at(f"DOWNLOAD {TRACE}") > procs[1]
    assert res["trace_file"]["last"].endswith("lfb read: scanline reg=00000100 val=00080000")
    assert "log_saved" not in res["trace_file"]             # no log came back: none saved


def test_collect_downloads_three_files_and_does_nothing_else(monkeypatch, tmp_path, capsys):
    files = {LOG: b"step: grSstWinOpen 1024x768 60Hz origin upper\n",
             TRACE: HEADER + b"9 SLI_AA_REQUEST: ExtEscape (kernel programs SLI/AA) reg=00000013 val=0\n",
             glidelab_run.DEFAULT_TRACE: None}
    box = RegBox(files, reg={(("HKLM", CLASS_KEY)): {"SSTH3_SLI_AA_CONFIGURATION": "5"}})
    rc = _main(monkeypatch, tmp_path, box, ["h", "fill", "--collect", "--save-dir", str(tmp_path / "c")])
    assert rc == 0
    # three DOWNLOADs, then registry READS only: no write, upload, launch
    assert box.timeline[:3] == [f"DOWNLOAD {LOG}", f"DOWNLOAD {TRACE}",
                                f"DOWNLOAD {glidelab_run.DEFAULT_TRACE}"]
    assert all(c == "HWPROFILE" or c.startswith("REGREAD ") for c in box.timeline[3:])
    assert not [c for c in box.timeline if c.split()[0] in ("REGWRITE", "UPLOAD", "EXECW", "EXEC")]
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["collect"] and out["log"]["last"].startswith("step: grSstWinOpen")
    assert out["trace"]["header"] and "SLI_AA_REQUEST: ExtEscape" in out["trace"]["last"]
    assert out["default_trace"]["error"] == "absent"
    assert Path(out["trace"]["saved"]).read_bytes() == files[TRACE]
    # the default path is the fork's HWC_TRACE_PATH
    assert glidelab_run.DEFAULT_TRACE == r"C:\vcr\glidelab\glidetrace.log"
    # no step log: nothing collected, and it says so
    box = RegBox({})
    assert _main(monkeypatch, tmp_path, box, ["h", "fill", "--collect", "--save-dir",
                                              str(tmp_path / "c")]) == 1
    assert all(c.startswith(("DOWNLOAD ", "REGREAD ")) or c == "HWPROFILE" for c in box.timeline)
    assert "NOTHING COLLECTED" in capsys.readouterr().out


# ---- review 2026-09-27: the Glide on the box, the configuration it opens -------------------


def _glidelab_unit():
    """glidelab.c's configuration and guard helpers, compiled on the host
    against a fake registry."""
    return "\n".join((
        "#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>",
        "typedef void *HKEY; typedef unsigned long DWORD; typedef long LONG;",
        "typedef unsigned char BYTE;",
        "#define ERROR_SUCCESS 0L", "#define KEY_READ 1", "#define REG_SZ 1", "#define REG_DWORD 4",
        "#define _snprintf snprintf",
        "#define HKEY_CURRENT_USER ((HKEY)1)", "#define HKEY_LOCAL_MACHINE ((HKEY)2)",
        "static struct { int cfg; } O = { -1 };",
        "struct fake { HKEY root; const char *key, *name; DWORD type; const char *val; };",
        "static struct fake REG[8]; static int nreg, dev0;",
        "static struct { HKEY root; char key[200]; } OPEN[16]; static int nopen;",
        "static LONG RegOpenKeyExA(HKEY root, const char *key, DWORD o, DWORD a, HKEY *out)",
        "{ int i, ok = dev0 && root == HKEY_LOCAL_MACHINE &&",
        "      !strcmp(key, \"SYSTEM\\\\CurrentControlSet\\\\Services\\\\3dfxvs\\\\Device0\");",
        "  (void) o; (void) a;",
        "  for (i = 0; i < nreg; i++) if (REG[i].root == root && !strcmp(REG[i].key, key)) ok = 1;",
        "  if (!ok) return 2;",
        "  OPEN[nopen].root = root; snprintf(OPEN[nopen].key, 200, \"%s\", key);",
        "  *out = (HKEY)(long)(100 + nopen++); return ERROR_SUCCESS; }",
        "static LONG RegQueryValueExA(HKEY h, const char *name, DWORD *r, DWORD *type, BYTE *buf, DWORD *n)",
        "{ int i, k = (int)(long)h - 100; (void) r;",
        "  for (i = 0; i < nreg; i++)",
        "    if (REG[i].root == OPEN[k].root && !strcmp(REG[i].key, OPEN[k].key) && !strcmp(REG[i].name, name)) {",
        "      *type = REG[i].type; snprintf((char *)buf, *n, \"%s\", REG[i].val);",
        "      *n = (DWORD)strlen(REG[i].val) + 1; return ERROR_SUCCESS; }",
        "  return 2; }",
        "static LONG RegCloseKey(HKEY h) { (void) h; return 0; }",
        _func(GLIDELAB, "static const char *json_esc(char *dst, size_t n, const char *s)"),
        _func(GLIDELAB, "static int aa_config(int cfg)"),
        _func(GLIDELAB, "static int glide_guarded(const char *ext)"),
        re.search(r"#define GLIDE_KEY_3DFXVS[^\n]*\n#define GLIDE_KEY_BANSHEE[^\n]*", GLIDELAB).group(0),
        _func(GLIDELAB, "static int reg_sz(HKEY root, const char *key, const char *name, char *val, DWORD vlen)"),
        _func(GLIDELAB, "static int glide_setting(const char *name, char *val, DWORD vlen, char *src, size_t slen)"),
        "static int g_eff_cfg = 2, g_eff_aa;", "static int g_eff_samples = 1;",
        "static char g_eff_why[400];",
        _func(GLIDELAB, "static void effective_config(void)"),
        "#define BAN \"SYSTEM\\\\CurrentControlSet\\\\Services\\\\banshee\\\\Device0\\\\glide\"",
        "#define DFX \"SYSTEM\\\\CurrentControlSet\\\\Services\\\\3dfxvs\\\\Device0\\\\glide\"",
        "static void add(HKEY r, const char *k, const char *n, DWORD t, const char *v)",
        "{ REG[nreg].root = r; REG[nreg].key = k; REG[nreg].name = n; REG[nreg].type = t;",
        "  REG[nreg++].val = v; }",
        "static void reset(int cfg) { nreg = 0; dev0 = 0; nopen = 0; O.cfg = cfg;",
        "  unsetenv(\"SSTH3_SLI_AA_CONFIGURATION\"); unsetenv(\"FX_GLIDE_AA_SAMPLE\"); }",
        "static void show(const char *tag) { effective_config();",
        "  printf(\"%s=%d %d|%s\\n\", tag, g_eff_cfg, g_eff_aa, g_eff_why); }",
        "int main(void) { char b[64];",
        "  reset(7); show(\"cfg\");",
        "  reset(-1); setenv(\"SSTH3_SLI_AA_CONFIGURATION\", \"3\", 1); show(\"env\");",
        "  reset(-1); add(HKEY_LOCAL_MACHINE, BAN, \"SSTH3_SLI_AA_CONFIGURATION\", REG_SZ, \"7\"); show(\"banshee\");",
        "  printf(\"old_banshee=%d\\n\", aa_config(O.cfg));",
        "  reset(-1); dev0 = 1; add(HKEY_CURRENT_USER, DFX, \"SSTH3_SLI_AA_CONFIGURATION\", REG_SZ, \"1\");",
        "  add(HKEY_LOCAL_MACHINE, BAN, \"SSTH3_SLI_AA_CONFIGURATION\", REG_SZ, \"5\"); show(\"hkcu3dfx\");",
        "  reset(-1); dev0 = 1; add(HKEY_LOCAL_MACHINE, BAN, \"SSTH3_SLI_AA_CONFIGURATION\", REG_SZ, \"7\"); show(\"dev0_skips_banshee\");",
        "  reset(-1); show(\"none\");",
        "  reset(-1); add(HKEY_LOCAL_MACHINE, BAN, \"SSTH3_SLI_AA_CONFIGURATION\", REG_DWORD, \"7\"); show(\"dword\");",
        "  reset(7); setenv(\"FX_GLIDE_AA_SAMPLE\", \"0\", 1); show(\"samples0\");",
        "  reset(5); setenv(\"FX_GLIDE_AA_SAMPLE\", \"4\", 1); show(\"samples4\");",
        "  printf(\"g1=%d g2=%d g3=%d g4=%d\\n\",",
        "    glide_guarded(\" PIXEXT RETRO3DFX_SLIAA_GUARD RETRO3DFX_AA_TRACE \"),",
        "    glide_guarded(\" PIXEXT RETRO3DFX_SLIAA_GUARD_OLD \"), glide_guarded(0),",
        "    glide_guarded(\" PIXEXT COMBINE TEXFMT RETRO3DFX_PARTIALROW \"));",
        "  printf(\"esc=%s\\n\", json_esc(b, sizeof b, \"C:\\\\a\\\"b\"));",
        "  return 0; }"))


def test_glidelab_knows_the_configuration_glide_will_really_open(tmp_path):
    """Without --cfg glidelab used aa_config(-1) - never AA - while Glide opened
    whatever its environment / registry held: a traced AA open kept its splash
    plugin, and nothing could refuse it. effective_config() follows our Glide's
    own chain (hwcGetenv + getRegPath, NT 5.x)."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - effective_config NOT run")
    (tmp_path / "e.c").write_text(_glidelab_unit())
    r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(tmp_path / "e"), str(tmp_path / "e.c")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(tmp_path / "e")], capture_output=True, text=True).stdout
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    def cfg(tag):
        v, why = got[tag].split("|", 1)
        return v, why
    assert cfg("cfg") == ("7 1", "cfg 7 from --cfg -> AA")
    assert cfg("env")[0] == "3 1" and "from environment" in cfg("env")[1]
    assert cfg("banshee")[0] == "7 1" and "HKLM\\SYSTEM\\CurrentControlSet\\Services\\banshee" in cfg("banshee")[1]
    assert got["old_banshee"] == "0"                 # the old decision: never AA without --cfg
    assert cfg("hkcu3dfx")[0] == "1 1" and cfg("hkcu3dfx")[1].startswith("cfg 1 from HKCU\\") and "3dfxvs" in cfg("hkcu3dfx")[1]
    assert cfg("dev0_skips_banshee")[0] == "2 0"     # 3dfxvs\Device0 exists: banshee is not read
    assert cfg("none") == ("2 0", "cfg 2 from Glide's default -> no AA")
    assert cfg("dword")[0] == "2 0"                  # REG_SZ only, as hwcGetenv
    assert cfg("samples0")[0] == "7 0" and "FX_GLIDE_AA_SAMPLE=0" in cfg("samples0")[1]
    assert cfg("samples4")[0] == "5 1"
    assert got["g1"].split() == ["1", "g2=0", "g3=0", "g4=0"] or \
        (got["g1"] == "1 g2=0 g3=0 g4=0")
    assert got["esc"] == 'C:\\\\a\\"b'


def test_glidelab_refuses_an_aa_open_on_a_glide_without_the_guard_before_any_window():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    code = _blank(main)
    init = code.index("p_grGlideInit();")
    ext = code.index("p_grGetString(GR_EXTENSION)")
    chk = code.index("if (g_eff_aa && !guarded) {")
    win = code.index("hwnd = make_window(O.w, O.h);")
    assert init < ext < chk < win < code.index("open_board(")
    blk = main[main.index("if (g_eff_aa && !guarded) {"):main.index("hwnd = make_window(O.w, O.h);")]
    assert "RESULT" in blk and "RETRO3DFX_SLIAA_GUARD" in blk and '\\"unguarded_glide\\":true' in blk
    assert _blank(blk).index("shutdown_glide()") < _blank(blk).index("return 13;")
    assert "json_esc(jd, sizeof jd, O.dll)" in blk     # a path in JSON is escaped
    # the marker glidelab looks for is the fork's
    assert glidelab_run.GUARD_MARKER.decode() in _func(GLIDELAB, "static int glide_guarded(const char *ext)")


def test_the_host_aa_set_is_glidelabs():
    listed = {int(x) for x in re.findall(r"cfg == (\d+)", _func(GLIDELAB, "static int aa_config(int cfg)"))}
    assert glidelab_run.AA_CFGS == listed
    assert not set(glidelab_run.SAFE_CFGS) & listed
    for v, aa in (("7", True), (" 3 ", True), ("5", False), ("0", False), ("", False),
                  (None, False), ("x", False)):
        assert glidelab_run.is_aa(v) is aa, v
    rv = glidelab_run.restore_value
    assert rv("5", 5) == "5" and rv("0", 5) == "0" and rv("2", 0) == "2"
    assert rv("7", 5) == "5" and rv(None, 5) == "5" and rv("", 0) == "0" and rv("junk", 5) == "5"


def _aa_argv(tmp_path, *extra):
    return ["h", "fill", "--res", "1024x768", "--refresh", "85",
            "--save-dir", str(tmp_path / "s")] + list(extra)


@pytest.mark.parametrize("dll", (UNGUARDED, None), ids=("unguarded", "unreadable"))
def test_an_aa_cfg_is_refused_on_an_unguarded_glide_before_anything_is_written(
        monkeypatch, tmp_path, capsys, dll):
    box = RegBox({glidelab_run.OUR_GLIDE: dll, LOG: GOOD_LOG},
                 reg={("HKLM", CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "5"}})
    assert _main(monkeypatch, tmp_path, box, _aa_argv(tmp_path, "--cfg", "7")) == 2
    assert box.timeline == [f"DOWNLOAD {glidelab_run.OUR_GLIDE}"]
    assert box.reg[("HKLM", CLASS_KEY)]["SSTH3_SLI_AA_CONFIGURATION"] == "5"
    out = capsys.readouterr().out
    assert "REFUSED" in out.upper() and "SLIAA_GUARD" in out


def test_a_non_aa_cfg_still_runs_on_any_glide_and_the_plan_names_the_dll(monkeypatch, tmp_path, capsys):
    box = RegBox({glidelab_run.OUR_GLIDE: UNGUARDED, LOG: UNTRACED_LOG},
                 reg={("HKLM", CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "2"}})
    assert _main(monkeypatch, tmp_path, box, _aa_argv(tmp_path, "--cfg", "5")) == 0
    out = capsys.readouterr().out
    import hashlib
    assert hashlib.md5(UNGUARDED).hexdigest() in out and "SLIAA-GUARD NO" in out
    # a non-AA cfg is not put back: nothing but its own REGWRITE
    assert [c for c in box.timeline if c.startswith("REGWRITE")] == \
        [f"REGWRITE HKLM {CLASS_KEY} SSTH3_SLI_AA_CONFIGURATION REG_SZ 5"]
    assert "aa_restore" not in out


@pytest.mark.parametrize("before,extra,after", (("5", (), "5"), ("0", (), "0"), ("3", (), "5"),
                                                (None, (), "5"), ("3", ("--restore-cfg", "2"), "2")),
                         ids=("was-5", "was-0", "was-aa", "was-absent", "restore-cfg"))
def test_an_aa_cfg_is_put_back_after_the_session(monkeypatch, tmp_path, capsys, before, extra, after):
    """`--cfg 7` is a REGWRITE that survives every reboot: after the session
    the value goes back - to what it was when that was not AA."""
    reg = {("HKLM", CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": before}} if before else {}
    box = RegBox({glidelab_run.OUR_GLIDE: GUARDED, LOG: GOOD_LOG}, reg=reg)
    assert _main(monkeypatch, tmp_path, box, _aa_argv(tmp_path, "--cfg", "7", *extra)) == 0
    writes = [i for i, c in enumerate(box.timeline) if c.startswith("REGWRITE")]
    assert len(writes) == 2 and writes[0] < box.at("EXECW") < writes[1]
    assert box.timeline[writes[1]].endswith(f"REG_SZ {after}")
    assert box.reg[("HKLM", CLASS_KEY)]["SSTH3_SLI_AA_CONFIGURATION"] == after
    rep = [json.loads(ln) for ln in capsys.readouterr().out.splitlines() if '"aa_restore"' in ln]
    assert rep and rep[0]["aa_restore"]["ok"] and rep[0]["aa_restore"]["before"] == before


@pytest.mark.parametrize("fails", ("silent", OSError("box gone")), ids=("no-readback", "dead"))
def test_an_aa_cfg_that_cannot_be_put_back_fails_the_run_loudly(monkeypatch, tmp_path, capsys, fails):
    box = RegBox({glidelab_run.OUR_GLIDE: GUARDED, LOG: GOOD_LOG},
                 reg={("HKLM", CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "5"}})

    real = box.cmd

    async def cmd(command, timeout=60.0):
        # the first REGWRITE (the --cfg) lands; the put-back fails
        if command.startswith("REGWRITE") and any(c.startswith("EXECW") for c in box.timeline):
            box.write_fails = fails
        return await real(command, timeout)
    box.cmd = cmd
    assert _main(monkeypatch, tmp_path, box, _aa_argv(tmp_path, "--cfg", "7")) == 1
    out = capsys.readouterr().out
    assert "AA CONFIGURATION LEFT ARMED" in out and "--collect --restore-cfg 5" in out


def test_trace_cfg_is_passed_only_with_a_trace(tmp_path):
    a, code = _parsed(["h", "fill", "--trace-cfg"])
    assert code == 2 and a is None
    a = _args(tmp_path, "--trace", "1", "--trace-cfg")
    box = FakeBox({LOG: GOOD_LOG, TRACE: HEADER})
    asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert "--trace 1 --trace-cfg" in box.timeline[box.at("EXECW")]
    a = _args(tmp_path, "--trace", "1")
    box = FakeBox({LOG: GOOD_LOG, TRACE: HEADER})
    asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert "--trace-cfg" not in box.timeline[box.at("EXECW")]
    # glidelab.exe refuses it without a trace too, before anything loads
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    assert '!strcmp(a, "--trace-cfg")' in main
    assert main.index("if (O.trace_cfg && O.trace <= 0) {") < main.index("LoadLibraryA(O.dll)")


def test_collect_banners_an_armed_aa_value_and_restores_only_when_asked(monkeypatch, tmp_path, capsys):
    reg = {("HKLM", CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "7"},
           ("HKLM", BANSHEE): {"SSTH3_SLI_AA_CONFIGURATION": "3"},
           ("HKCU", BANSHEE): {"SSTH3_SLI_AA_CONFIGURATION": "5"}}
    files = {LOG: b"step: grSstWinOpen\n"}
    box = RegBox(files, reg=reg)
    rc = _main(monkeypatch, tmp_path, box, ["h", "fill", "--collect", "--save-dir", str(tmp_path / "c")])
    assert rc == 1
    text = capsys.readouterr().out
    assert "AA CONFIGURATION ARMED" in text and "--collect --restore-cfg 5" in text
    out = json.loads([ln for ln in text.splitlines() if ln.startswith("{")][-1])
    armed = {(r["root"], r["key"]) for r in out["registry"] if r["aa"]}
    assert armed == {("HKLM", CLASS_KEY), ("HKLM", BANSHEE)}
    assert not [c for c in box.timeline if c.startswith("REGWRITE")]
    # every place a Glide reads it from was looked at
    for root, key in [("HKLM", CLASS_KEY)] + [(r, k) for k in glidelab_run.GLIDE_SERVICE_KEYS
                                              for r in ("HKCU", "HKLM")]:
        assert f"REGREAD {root} {key}" in box.timeline
    # --restore-cfg 5: written where it was AA, and read back
    box = RegBox(files, reg=reg)
    rc = _main(monkeypatch, tmp_path, box, ["h", "fill", "--collect", "--restore-cfg", "5",
                                            "--save-dir", str(tmp_path / "c")])
    assert rc == 0
    assert sorted(c for c in box.timeline if c.startswith("REGWRITE")) == sorted(
        f"REGWRITE HKLM {k} SSTH3_SLI_AA_CONFIGURATION REG_SZ 5" for k in (CLASS_KEY, BANSHEE))
    assert box.reg[("HKCU", BANSHEE)]["SSTH3_SLI_AA_CONFIGURATION"] == "5"     # untouched
    out = json.loads([ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("{")][-1])
    assert all(r["ok"] for r in out["restored"])
    # an AA value is not something --restore-cfg may write
    a, code = _parsed(["h", "fill", "--collect", "--restore-cfg", "7"])
    assert code == 2 and a is None



# ---- our Glide's other opt-ins: RETRO_GLIDE_AA_LFB_READ and RETRO_GLIDE_MAPLOG --------
# (2026-09-27, a tool gap from the v56k plan's supervised checklist). Our h5
# Glide reads both with a plain getenv - the process environment only, never
# the registry - so glidelab.exe sets them with glide_env before the DLL
# loads. RETRO_GLIDE_AA_LFB_READ=1 re-enables the multi-chip AA LFB read that
# froze .124 on cfg 3, so it takes --i-am-at-the-box, in glidelab_run.py AND
# in glidelab.exe, and without the flag an inherited value is overridden.

MAPLOG = LOG + ".maplog"
MAPLOG_DATA = (b"pid=1212 chips=4 realChips=4\n"
               b"  chip 0 base0 0xd0000000 state=MEM_COMMIT protect=0x204\n")


def test_glidelab_sets_our_glides_opt_ins_in_its_environment_never_the_registry():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    code = _blank(main)
    load = main.index("LoadLibraryA(O.dll)")
    # (--maplog's parse is pinned by test_glidelab_maplog_without_a_path_is_refused_not_dropped)
    for flag, dst in (('"--aa-lfb-read"', "g_aa_lfb_read = 1;"), ('"--i-am-at-the-box"', "g_at_box = 1;")):
        assert re.search(r"!strcmp\(a, " + re.escape(flag) + r"\)[^;]*\) \{? ?" + re.escape(dst.split(";")[0]),
                         main), flag
    # refused without the confirmation - rc 2, before the DLL loads or any window
    refuse = main.index('aa_lfb_read_env(g_aa_lfb_read, g_at_box, getenv("RETRO_GLIDE_AA_LFB_READ"), '
                        '&lfb_env) < 0')
    assert refuse < load < main.index("hwnd = make_window(")
    assert re.search(r"&lfb_env\) < 0\) \{[^}]*return 2;", code)
    assert "--i-am-at-the-box: a multi-chip AA LFB read froze .124 (cfg 3)" in main
    # both through glide_env (msvcrt's copy, which Glide's getenv reads), before the load
    for var, val in (("RETRO_GLIDE_AA_LFB_READ", "lfb_env"), ("RETRO_GLIDE_MAPLOG", "g_maplog")):
        assert main.index(f'glide_env("{var}", {val})') < load, var
    # the fork appends to the mapping log: the old one goes first
    assert main.index("DeleteFileA(g_maplog);") < main.index('glide_env("RETRO_GLIDE_MAPLOG"')
    # never the registry: glidelab.c writes no key at all
    for w in ("RegSetValue", "RegCreateKey", "RegDeleteValue", "RegDeleteKey", "SHSetValue"):
        assert w not in _blank(GLIDELAB), w
    # the RESULT says when AA LFB reads were let through
    assert ',\\"aa_lfb_read\\":1' in _func(GLIDELAB, "static const char *tail_json(void)")
    # the pass-throughs live outside O, whose layout the tests above pin
    assert "static int         g_aa_lfb_read, g_at_box;" in GLIDELAB


def test_glidelab_aa_lfb_read_decision_runs():
    """aa_lfb_read_env, compiled from glidelab.c and run: "1" only when asked
    AND confirmed; asked without the confirmation is refused; not asked, an
    inherited value is overridden with "0" (the fork honours exactly "1")."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - aa_lfb_read_env was NOT run")
    import tempfile
    body = "\n".join((
        "#include <stdio.h>",
        _func(GLIDELAB, "static int aa_lfb_read_env(int asked, int at_box, const char *inherited, "
                        "const char **value)"),
        "static void t(int a, int b, const char *in) { const char *v = (const char *)1;",
        '  int rc = aa_lfb_read_env(a, b, in, &v);',
        '  printf("%d%d%s=%d:%s\\n", a, b, in ? in : "N", rc, v ? v : "NULL"); }',
        "int main(void) {",
        '  t(0,0,0); t(0,0,"1"); t(0,0,""); t(0,1,"1"); t(0,1,0);',
        '  t(1,0,0); t(1,0,"1"); t(1,1,0); t(1,1,"0"); t(1,1,"1");',
        "  return 0; }"))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "l.c").write_text(body)
        r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(Path(d) / "l"), str(Path(d) / "l.c")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "l")], capture_output=True, text=True).stdout
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    assert got == {"00N": "0:NULL", "001": "0:0", "00": "0:NULL", "011": "0:0", "01N": "0:NULL",
                   "10N": "-1:NULL", "101": "-1:NULL", "11N": "0:1", "110": "0:1", "111": "0:1"}


def test_aa_lfb_read_needs_the_confirmation_before_anything_connects(monkeypatch, tmp_path, capsys):
    a, code = _parsed(["h", "fill", "--aa-lfb-read"])
    assert code == 2 and a is None                      # argparse: refused
    a = _args(tmp_path, "--aa-lfb-read", "--i-am-at-the-box")
    assert a.aa_lfb_read and a.i_am_at_the_box and not a.maplog
    # a caller's own namespace without the confirmation: nothing is launched
    a.i_am_at_the_box = False
    box = FakeBox({LOG: GOOD_LOG})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert res["refused"] and "--i-am-at-the-box" in res["error"] and box.timeline == []
    # nor through main_async: refused before the box is asked anything
    a, code = _parsed(["h", "fill", "--aa-lfb-read", "--i-am-at-the-box"])
    box = FakeBox({LOG: GOOD_LOG})
    a.i_am_at_the_box = False
    monkeypatch.setattr(glidelab_run.vb, "Box", lambda ip: box)
    assert asyncio.run(glidelab_run.main_async(a)) == 2 and box.timeline == []


def test_aa_lfb_read_is_passed_to_glidelab_only_when_confirmed(monkeypatch, tmp_path, capsys):
    a = _args(tmp_path, "--aa-lfb-read", "--i-am-at-the-box")
    box = FakeBox({LOG: GOOD_LOG})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    assert "error" not in res
    assert "--aa-lfb-read --i-am-at-the-box" in box.timeline[box.at("EXECW")]
    a = _args(tmp_path)
    box = FakeBox({LOG: GOOD_LOG})
    asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    ex = box.timeline[box.at("EXECW")]
    assert "--aa-lfb-read" not in ex and "--i-am-at-the-box" not in ex and "--maplog" not in ex
    # the plan says so, loudly
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: GOOD_LOG}),
                 _aa_argv(tmp_path, "--aa-lfb-read", "--i-am-at-the-box")) == 0
    assert "AA LFB READS ALLOWED" in capsys.readouterr().out


def test_a_maplog_session_deletes_the_old_log_and_brings_the_new_one_home(tmp_path):
    a = _args(tmp_path, "--maplog")
    box = FakeBox({LOG: GOOD_LOG, MAPLOG: MAPLOG_DATA})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    ex = box.at("EXECW")
    assert f"--maplog {MAPLOG}" in box.timeline[ex]
    assert box.at(f'del /f /q "{MAPLOG}"') < ex < box.at(f"DOWNLOAD {MAPLOG}")
    m = res["maplog_file"]
    assert "maplog_error" not in res and "error" not in res
    assert m["passes"] == 1 and m["lines"] == 2 and m["last"].startswith("  chip 0 base0")
    assert Path(m["saved"]).read_bytes() == MAPLOG_DATA and Path(m["saved"]).parent == tmp_path / "saved"
    assert glidelab_run.maplog_path(LOG) == MAPLOG


@pytest.mark.parametrize("data", (None, b"", b"not a mapping log\n", OSError("dropped"),
                                  b"pid=12 GLIDE FATAL: grSstWinOpen failed\n"),
                         ids=("absent", "empty", "no-pid-line", "download-raised",
                              "fatal-only-is-not-a-mapping-pass"))
def test_a_maplog_asked_for_and_not_produced_fails_the_run(monkeypatch, tmp_path, data):
    a = _args(tmp_path, "--maplog")
    res = asyncio.run(glidelab_run.run_mode(FakeBox({LOG: GOOD_LOG, MAPLOG: data}), a, "fill"))
    assert res["maplog_error"] and "error" not in res
    argv = ["h", "fill", "--res", "1024x768", "--refresh", "85", "--maplog",
            "--save-dir", str(tmp_path / "s")]
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: GOOD_LOG, MAPLOG: data}), argv) == 1
    assert _main(monkeypatch, tmp_path, FakeBox({LOG: GOOD_LOG, MAPLOG: MAPLOG_DATA}), argv) == 0


def test_glidelab_maplog_without_a_path_is_refused_not_dropped():
    """`--maplog` as the last argument, or followed by another option, used to
    be skipped silently (the run went ahead with no map log); it now reaches
    the 'needs a file path' refusal (review 2026-09-27)."""
    src = (Path(__file__).resolve().parents[2] / "voodoo-cleanroom" / "vcr-kmd" / "tools"
           / "glidelab.c").read_text()
    assert "g_maplog = (v && v[0] != '-') ? v : \"\";" in src
    assert '!strcmp(a, "--maplog") && v)' not in src
    assert src.index("g_maplog = (v && v[0] != '-')") < src.index("--maplog needs a file path")


# ---- fill's textured and Z cases, and 2PPC (2026-12-04) --------------------------------
# On the V5 6000 our D3D HAL (d3dprobe perf --fill, linear, one pixel a clock)
# measured 0.955 px/clk untextured, 0.452 with one texture and 0.236 with a
# texture and Z; Glide's untextured fill reads 1.98. glidelab fill --tex 0|1|2,
# --zt and --point put Glide on d3dprobe's cases; --no2ppc turns 2PPC off.
# FX_GLIDE_2PPC is read once, in grGlideInit, and its values are 3dfx's own:
# below 0 off, 0 "Glide decides" (on where these rows are measured), above 0 on
# - so --no2ppc is -1, and without it 1 is pinned.

D3DPROBE = (TOOLS / "d3dprobe.c").read_text()
FILL_LOG = r"C:\vcr\glidelab\fill.log"
BANDS_LOG = r"C:\vcr\glidelab\bands.log"


def _block(text, at):
    """text[at:] up to the end of the first {...} block that opens after `at`
    (braces in strings and comments do not count)."""
    b = _blank(text)
    o = b.index("{", at)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[at:i + 1]
    raise AssertionError(text[at:at + 60])


def _flat(text):
    return re.sub(r"\s+", " ", text)


def test_glidelab_fill_options_are_parsed_outside_o_and_refused_before_anything_loads():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    load = main.index("LoadLibraryA(O.dll)")
    # parsed into pass-through globals: O's layout is pinned by the tests above
    assert "parse_tex(v, &g_fill_tex)" in main
    for flag, dst in (('"--zt"', "g_fill_zt = 1;"), ('"--point"', "g_fill_point = 1;"),
                      ('"--no2ppc"', "g_no2ppc = 1;")):
        assert re.search(r"!strcmp\(a, " + re.escape(flag) + r"\)\) " + re.escape(dst), main), flag
    assert re.search(r"static int\s+g_fill_tex, g_fill_zt, g_fill_point;", GLIDELAB)
    assert re.search(r"static int\s+g_no2ppc;", GLIDELAB)
    assert not re.search(r"\bO\.(tex|zt|point|no2ppc)\b", _blank(GLIDELAB))
    # a --tex with no value, or not 0..2, is refused below - never dropped
    tex = main[main.index('!strcmp(a, "--tex")'):]
    tex = tex[:tex.index("else if")]
    assert 'bad_tex = v ? v : "";' in tex and "if (!parse_tex(v, &g_fill_tex))" in tex
    # each refusal: a RESULT error and rc 2, before the DLL loads or anything switches
    for cond in ("if (bad_tex) {",
                 'if ((g_fill_tex || g_fill_zt || g_fill_point) && strcmp(O.mode, "fill")) {',
                 "if (g_fill_point && !g_fill_tex) {"):
        at = main.index(cond)
        blk = _block(main, at)
        assert at < load and "RESULT" in blk and re.search(r"\breturn 2;\s*\}$", blk), cond
    # the refused value reaches the JSON escaped (it is anything argv held)
    assert "json_esc(jv, sizeof jv, bad_tex)" in _block(main, main.index("if (bad_tex) {"))
    # --no2ppc is every mode's: no refusal names it
    assert "g_no2ppc" not in _blank(main[main.index("if (bad_tex) {"):main.index("if (rescode < 0)")])


def test_glidelab_fill_helpers_run_and_mirror_d3dprobe():
    """parse_tex, fill_checker and fill_ooz compiled from glidelab.c and run;
    the checker and the depth are d3dprobe perf_fill's, in its own words."""
    # the source says what d3dprobe says
    chk = _func(GLIDELAB, "static void fill_checker(unsigned short *t, int size, unsigned c0, unsigned c1)")
    dchk = D3DPROBE[D3DPROBE.index("D3DPOOL_MANAGED, &t);"):D3DPROBE.index("static int perf_fill(")]
    # G01 (integrated 2026-12-05) made d3dprobe's checker checker_n(size, shift,
    # ..), with checker() = checker_n(size, 3, ..): the same 8x8 cells
    assert "((x >> 3) + (y >> 3)) & 1 ? c1 : c0" in chk
    assert "((x >> shift) + (y >> shift)) & 1 ? c1 : c0" in dchk
    assert "return checker_n(size, 3, c0, c1);" in dchk
    expr = "((c >> 19 & 31) << 11) | ((c >> 10 & 63) << 5) | (c >> 3 & 31)"
    assert expr in chk and expr in dchk, expr
    for d3d, glide in (("checker(256, 0xffffffff, 0xff808080)", "fill_checker(tex, 256, 0xffffffffu, 0xff808080u)"),
                       ("checker(256, 0xffc0c0c0, 0xff404040)", "fill_checker(tex, 256, 0xffc0c0c0u, 0xff404040u)")):
        assert d3d in D3DPROBE and glide in GLIDELAB, glide
    assert "float z = 0.9f - 0.8f * (float)(k + 1) / (float)(L + 1);" in D3DPROBE
    assert "0.9f - 0.8f * (float)(l + 1) / (float)(layers + 1)" in _func(GLIDELAB, "static float fill_ooz(int l, int layers)")
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - the fill helpers were NOT run")
    import tempfile
    body = "\n".join((
        "#include <stdio.h>",
        "#define GLIDELAB_MAX_TEX %d" % int(re.search(r"#define GLIDELAB_MAX_TEX (\d+)", GLIDELAB).group(1)),
        _func(GLIDELAB, "static int parse_tex(const char *v, int *out)"),
        chk,
        _func(GLIDELAB, "static float fill_ooz(int l, int layers)"),
        "static unsigned short t0[256 * 256], t1[256 * 256];",
        "int main(void) {",
        '  const char *in[] = {"0", "1", "2", "3", "9", "-1", "", "1x", "12", " 1", 0};',
        "  int i, v, L;",
        "  for (i = 0; in[i]; i++) { int ok; v = -7; ok = parse_tex(in[i], &v);",
        '                            printf("%s=%d:%d\\n", in[i], ok, v); }',
        '  printf("null=%d\\n", parse_tex(0, &v));',
        "  fill_checker(t0, 256, 0xffffffffu, 0xff808080u);",
        "  fill_checker(t1, 256, 0xffc0c0c0u, 0xff404040u);",
        '  printf("t0=%04x %04x %04x %04x %04x %04x\\n", t0[0], t0[7], t0[8], t0[8 * 256],',
        "         t0[8 * 256 + 8], t0[255 * 256 + 255]);",
        '  printf("t1=%04x %04x\\n", t1[0], t1[8]);',
        "  for (L = 1; L <= 16; L *= 2) {",
        '    printf("L%d=", L);',
        '    for (i = 0; i < L; i++) printf("%.4f ", fill_ooz(i, L));',
        '    printf("\\n"); }',
        "  return 0; }"))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "f.c").write_text(body)
        r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(Path(d) / "f"), str(Path(d) / "f.c")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "f")], capture_output=True, text=True).stdout
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    for ok, n in (("0", 0), ("1", 1), ("2", 2)):
        assert got[ok] == f"1:{n}"
    for bad in ("3", "9", "-1", "", "1x", "12", " 1"):
        assert got[bad] == "0:-7", bad                      # refused, and nothing stored
    assert got["null"] == "0"
    # 8x8 cells starting with c0; RGB565 of white, 0x808080, 0xc0c0c0, 0x404040
    assert got["t0"].split() == ["ffff", "ffff", "8410", "8410", "ffff", "ffff"]
    assert got["t1"].split() == ["c618", "4208"]
    for L in (1, 2, 4, 8, 16):
        z = [float(x) for x in got[f"L{L}"].split()]
        assert len(z) == L and all(0 < a < 65535 for a in z), L
        assert all(a > b for a, b in zip(z, z[1:])), L      # LEQUAL against the last: passes
        assert all(abs(a - 65535 * (0.9 - 0.8 * (i + 1) / (L + 1))) < 0.05 for i, a in enumerate(z))


def test_glidelab_fill_cases_set_d3dprobes_state_in_glides_terms():
    st = _flat(_func(GLIDELAB, "static int fill_cases_state(void)"))
    # one 256x256 RGB565 level (no mip levels), WRAP both ways, bilinear unless --point
    for s in ("info.smallLodLog2 = info.largeLodLog2 = GR_LOD_LOG2_256;",
              "info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;", "info.format = GR_TEXFMT_RGB_565;",
              "p_grTexMipMapMode(tmu, GR_MIPMAP_DISABLE, FXFALSE);",
              "p_grTexClampMode(tmu, GR_TEXTURECLAMP_WRAP, GR_TEXTURECLAMP_WRAP);",
              "p_grTexFilterMode(tmu, filt, filt);",
              "filt = g_fill_point ? GR_TEXTUREFILTER_POINT_SAMPLED : GR_TEXTUREFILTER_BILINEAR;",
              "p_grTexDownloadMipMap(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);",
              "p_grTexSource(tmu, a, GR_MIPMAPLEVELMASK_BOTH, &info);"):
        assert s in st, s
    # one TMU per texture, and --tex 2 refused on a Glide with fewer TMUs
    assert "for (tmu = 0; tmu < g_fill_tex; tmu++) {" in st
    assert "p_grGet(GR_NUM_TMU, sizeof ntmu, &ntmu);" in st and "if (ntmu < g_fill_tex) {" in st
    # tex 2: TMU1's texel scaled by TMU0's (d3dprobe stage 1, MODULATE(TEXTURE, CURRENT));
    # tex 1: TMU0's alone - TMU1 unused, the case Glide draws two pixels a clock
    two = st[st.index("if (g_fill_tex >= 2) {"):st.index("} else {", st.index("if (g_fill_tex >= 2) {"))]
    assert ("p_grTexCombine(GR_TMU1, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, "
            "GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);") in two
    assert ("p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL, "
            "GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);") in two
    one = st[st.index("} else {", st.index("if (g_fill_tex >= 2) {")) + len("} else {"):]
    assert one.index("p_grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_LOCAL,") < one.index("}")
    assert "GR_TMU1" not in one[:one.index("}")]
    # stage 0, MODULATE(TEXTURE, DIFFUSE): the texel times the constant colour
    assert ("p_grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL, "
            "GR_COMBINE_LOCAL_CONSTANT, GR_COMBINE_OTHER_TEXTURE, FXFALSE);") in st
    # the vertex layout is fvtx's
    assert "typedef struct { float x, y, ooz, oow, s, t; } fvtx;" in GLIDELAB
    for p, off, on in (("GR_PARAM_XY", 0, "GR_PARAM_ENABLE"),
                       ("GR_PARAM_Z", 8, "g_fill_zt ?"), ("GR_PARAM_Q", 12, "g_fill_tex ?"),
                       ("GR_PARAM_ST0", 16, "g_fill_tex ?"), ("GR_PARAM_ST1", 16, "g_fill_tex >= 2 ?")):
        assert f"p_grVertexLayout({p}, {off}, {on}" in st, p
    # s = x, t = y over the window rectangle: 1:1 on a 256-texel texture - every
    # vertex (compiled and drawn: test_fill_quad_is_the_window_rectangle_mapped_1to1)
    q = _flat(_func(GLIDELAB, "static void fill_quad(float ooz)"))
    for v in ("v0 = { 0, 0, ooz, 1.0f, 0, 0 }", "v1 = { w, 0, ooz, 1.0f, w, 0 }",
              "v2 = { w, h, ooz, 1.0f, w, h }", "v3 = { 0, h, ooz, 1.0f, 0, h }"):
        assert v in q, v
    # Z: the z-buffer, LEQUAL, written - set before any clear (grBufferClear
    # clears the depth buffer only while it is on and written)
    zt = st.index("if (g_fill_zt) {")
    for s in ("p_grDepthBufferMode(GR_DEPTHBUFFER_ZBUFFER);", "p_grDepthBufferFunction(GR_CMP_LEQUAL);",
              "p_grDepthMask(FXTRUE);"):
        assert st.index(s) > zt, s
    assert "GFN(void, grDepthBufferFunction, (GrCmpFnc_t))" in GLIDELAB
    assert "B(grDepthBufferFunction);" in _func(GLIDELAB, "static int bind_glide(void)")
    # every texture/depth entry point checked before it is called: a RESULT, rc 9
    assert re.search(r"if \(!p_grDepthBufferMode \|\| !p_grDepthBufferFunction \|\| !p_grDepthMask\) \{"
                     r"[^}]*return 9;", _blank(st))
    for fn in ("p_grTexFilterMode", "p_grTexMipMapMode", "p_grTexClampMode", "p_grTexDownloadMipMap"):
        assert f"!{fn}" in st, fn


def test_the_fill_loop_keeps_the_old_rows_and_clears_only_for_z():
    fill = _func(GLIDELAB, "static int do_fill(void)")
    b = _blank(fill)
    # state, then the warm-up's clear; a refused state ends the mode
    assert b.index("flat_state();") < b.index("fill_cases_state()") < b.index("p_grBufferClear(")
    assert "if (cases && (rc = fill_cases_state()) != 0)" in fill
    assert "const int cases = g_fill_tex || g_fill_zt;" in fill
    timed = _block(fill, fill.index("for (f = 0; f < O.frames && !g_focus_lost; f++) {"))
    # the clear (d3dprobe's colour, depth 0xffff) only with --zt, once a frame
    assert re.search(r"if \(g_fill_zt\)\s*p_grBufferClear\(0x00202060u, 0, 0xffff\);", timed)
    assert timed.count("p_grBufferClear(") == 1
    # the flat case: the old per-layer colour and the old quad, as before
    assert "0x80000000u | ((f * 7 + l * 53) & 0xff) << 16 |" in timed
    assert re.search(r"if \(cases\)\s*fill_quad\(fill_ooz\(l, O\.layers\)\);\s*else\s*"
                     r"quad\(0, 0, \(float\)O\.w, \(float\)O\.h\);", timed)
    # a textured layer is modulated by d3dprobe's diffuse: white, or 50% alpha with --blend
    assert "const GrColor_t texcol = O.blend ? 0x80ffffffu : 0xffffffffu;" in fill
    assert "p_grConstantColorValue(g_fill_tex ? texcol :" in timed


def test_the_fill_result_keeps_every_key_and_says_which_case_it_measured():
    fill = _func(GLIDELAB, "static int do_fill(void)")
    at = fill.index('say("RESULT {\\"mode\\":\\"fill\\",\\"res')
    call = fill[at:fill.index(");", at) + 2]
    keys = re.findall(r'\\"(\w+)\\":', call)
    old = ["mode", "res", "cfg", "chips", "frames", "frames_run", "layers", "blend",
           "seconds", "fps", "mpix_s"]
    assert [k for k in keys if k in old] == old                   # every old key, in order
    assert keys[keys.index("blend") + 1:keys.index("seconds")] == ["tex", "zt", "point"]
    assert "O.blend, g_fill_tex, g_fill_zt, g_fill_point, t," in _flat(call)
    assert re.search(r"tail_json\(\)\);$", call)
    # "no2ppc" in every mode's RESULT (tail_json), and what the box held when it held one
    tail = _func(GLIDELAB, "static const char *tail_json(void)")
    assert ',\\"no2ppc\\":%d' in tail and "g_aa_jitter_zero ? " in tail
    assert re.search(r'if \(g_2ppc_was\[0\]\)\s*_snprintf\(was, sizeof was, ",\\"inherited_2ppc\\":\\"%s\\"", '
                     r"g_2ppc_was\);", tail)
    assert "g_no2ppc, was," in _flat(tail)
    # ... and the swap interval the box held (a fill row under it counted retraces)
    assert re.search(r'if \(g_swap_was\[0\]\)\s*_snprintf\(sw, sizeof sw, '
                     r'",\\"inherited_swapinterval\\":\\"%s\\"", g_swap_was\);', tail)
    assert "g_no2ppc, was, sw," in _flat(tail)


def test_tail_json_is_whole_json_with_every_flag_set():
    """tail_json() compiled and run with every optional key at once and the
    longest inherited value glidelab keeps: one JSON object, nothing cut."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - tail_json NOT run")
    import tempfile
    raw = '\\"' * 8 + "\\"                                        # 17 chars, all escaped
    body = "\n".join((
        "#include <stdio.h>", "#include <string.h>", "#define _snprintf snprintf",
        "static struct { int trace; } O = { 2 };",
        "static int g_opened_hz = 85, g_aa_lfb_read = 1, g_aa_jitter_zero = 1, g_no2ppc = 1;",
        "static int g_focus_lost = 1;",
        "static char g_2ppc_was[40];",
        "static char g_swap_was[40];",
        _func(GLIDELAB, "static const char *json_esc(char *dst, size_t n, const char *s)"),
        _func(GLIDELAB, "static const char *tail_json(void)"),
        "int main(void) {",
        f"  json_esc(g_2ppc_was, sizeof g_2ppc_was, {json.dumps(raw)});",
        f"  json_esc(g_swap_was, sizeof g_swap_was, {json.dumps(raw)});",
        '  printf("{%s}\\n", tail_json() + 1);',
        "  g_2ppc_was[0] = 0; g_no2ppc = 0; g_focus_lost = 0; O.trace = 0;",
        "  g_aa_lfb_read = 0; g_aa_jitter_zero = 0;",
        '  printf("{%s}\\n", tail_json() + 1);',
        "  g_swap_was[0] = 0;",
        '  printf("{%s}\\n", tail_json() + 1);',
        "  return 0; }"))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "t.c").write_text(body)
        r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(Path(d) / "t"), str(Path(d) / "t.c")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "t")], capture_output=True, text=True).stdout
    full, swap_only, plain = (json.loads(ln) for ln in out.splitlines())
    assert full == {"opened_hz": 85, "trace": 2, "aa_lfb_read": 1, "aa_jitter": "zero", "no2ppc": 1,
                    "inherited_2ppc": raw, "inherited_swapinterval": raw, "focus_lost": True,
                    "error": "the window lost the foreground while the board held the mode - run ended"}
    assert swap_only == {"opened_hz": 85, "no2ppc": 0, "inherited_swapinterval": raw, "focus_lost": False}
    assert plain == {"opened_hz": 85, "no2ppc": 0, "focus_lost": False}


def test_glidelab_sets_fx_glide_2ppc_in_every_run_before_glide_initialises():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    b = _blank(main)
    env = main.index('glide_env("FX_GLIDE_2PPC", g_no2ppc ? "-1" : "1")')
    inherited = main.index('glide_setting("FX_GLIDE_2PPC"')
    # what the box held is read (and reported) first; set before the DLL
    # loads, hence before grGlideInit reads it
    assert inherited < env < main.index("LoadLibraryA(O.dll)") < main.index("p_grGlideInit();")
    assert main.count('glide_env("FX_GLIDE_2PPC"') == 1
    assert "json_esc(g_2ppc_was, sizeof g_2ppc_was, was);" in main
    # in EVERY run - a bare block, not under `if (g_no2ppc)`: without the flag
    # "1" is pinned, so a registry value cannot make a default row 1PPC
    depth, i = 0, env
    while True:
        i -= 1
        if b[i] == "}":
            depth += 1
        elif b[i] == "{":
            if depth == 0:
                break
            depth -= 1
    assert b[:i].rstrip()[-1] in ";}", "FX_GLIDE_2PPC is set under a condition"
    # a setting that could not be made ends the run before anything loads
    blk = _block(main, main.index('if (!glide_env("FX_GLIDE_2PPC"'))
    assert "RESULT" in blk and re.search(r"\breturn 2;\s*\}$", blk)
    # never the registry - glidelab.c writes no key (pinned for every setting above);
    # through glide_env, i.e. msvcrt's copy, which Glide's getenv reads
    assert "SetEnvironmentVariableA" not in _blank(main)


def test_minus_one_is_the_value_that_turns_2ppc_off_in_glides_own_source():
    """3dfx's h5 Glide (the 2000 SourceForge check-in, kept by KoolSmoky and
    our fork): FX_GLIDE_2PPC is read once, in grGlideInit, with atol; below 0
    = off, 0 = Glide decides, above 0 = on, absent = 1. Glide's own choice at
    16 bpp is ON at every resolution glidelab opens but 1600x1200 - so "0"
    would leave 2PPC on exactly where these rows are measured."""
    if GPCI is None:
        pytest.skip("retro3dfx-glide clone absent - FX_GLIDE_2PPC's values NOT checked against "
                    "Glide's source")
    src = GPCI.parent
    gpci = GPCI.read_text(encoding="latin-1")
    assert 'GLIDE_GETENV("FX_GLIDE_2PPC", 1L)' in _func(gpci, "_GlideInitEnvironment(void)")
    assert re.search(r"#define GLIDE_GETENV\(__envVar, __defVal\) \\\s*"
                     r"\(\(\(envStr = GETENV\(__envVar\)\) == NULL\) \? \(__defVal\) : atol\(envStr\)\)", gpci)
    dig = (src / "diglide.c").read_text(encoding="latin-1")
    assert "_GlideInitEnvironment();" in _func(dig, "GR_DIENTRY(grGlideInit, void, (void))")
    gsst = _blank((src / "gsst.c").read_text(encoding="latin-1"))
    assert re.search(r"if \(_GlideRoot\.environment\.do2ppc < 0\) \{\s*gc->do2ppc = FXFALSE;\s*\}\s*"
                     r"else if \(_GlideRoot\.environment\.do2ppc\) \{\s*gc->do2ppc = FXTRUE;\s*\}", gsst)
    sw = gsst[gsst.index("if (gc->grPixelSize <= 2)"):gsst.index("else if (gc->grPixelSize == 4)")]
    assert re.search(r"case GR_RESOLUTION_1600x1200:\s*break;", sw)
    assert re.search(r"default:\s*gc->do2ppc = FXTRUE;", sw)
    res = re.findall(r'\{ "(\d+x\d+)", GR_RESOLUTION_\1 \}', GLIDELAB)
    assert len(res) == 6 and "1600x1200" in res
    for r in res:
        if r != "1600x1200":
            assert f"GR_RESOLUTION_{r}:" not in sw, r            # Glide's default: on


def test_glidelab_pins_fx_glide_swapinterval_in_every_run_before_glide_initialises():
    """.124 holds FX_GLIDE_SWAPINTERVAL=1 (machine and user environment) for the
    games, and Glide lets it replace every grBufferSwap's interval: fill's
    swap(0) waited for the retrace and the 2026-12-04 Glide fill rows read
    85/3, /4, /6, /7, /9 fps at 85 Hz - retraces, not pixels. glidelab pins
    -1 (honour the app) in EVERY run, after reading what the box held and
    before the DLL loads."""
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    b = _blank(main)
    env = main.index('glide_env("FX_GLIDE_SWAPINTERVAL", "-1")')
    inherited = main.index('glide_setting("FX_GLIDE_SWAPINTERVAL"')
    assert inherited < env < main.index("LoadLibraryA(O.dll)") < main.index("p_grGlideInit();")
    assert main.count('glide_env("FX_GLIDE_SWAPINTERVAL"') == 1
    assert "json_esc(g_swap_was, sizeof g_swap_was, was);" in main
    # a bare block, not under a condition: every mode, every run
    depth, i = 0, env
    while True:
        i -= 1
        if b[i] == "}":
            depth += 1
        elif b[i] == "{":
            if depth == 0:
                break
            depth -= 1
    assert b[:i].rstrip()[-1] in ";}", "FX_GLIDE_SWAPINTERVAL is set under a condition"
    blk = _block(main, main.index('if (!glide_env("FX_GLIDE_SWAPINTERVAL"'))
    assert "RESULT" in blk and re.search(r"\breturn 2;\s*\}$", blk)
    # fill asks for no retrace, so with the pin its rows are pixels again
    fill = _blank(_func(GLIDELAB, "static int do_fill(void)"))
    assert "p_grBufferSwap(0);" in fill and "p_grBufferSwap(1)" not in fill


def test_minus_one_is_glides_own_default_and_from_zero_up_it_overrides_every_swap():
    """3dfx's h5 Glide: FX_GLIDE_SWAPINTERVAL is read once, in grGlideInit,
    GLIDE_GETENV(.., -1L) - atol, absent = -1 - and grBufferSwap replaces its
    argument with that value whenever it is >= 0. So "-1" is "honour each
    swap", and a box's "1" (or "0") silently decides every Glide app's swaps."""
    if GPCI is None:
        pytest.skip("retro3dfx-glide clone absent - FX_GLIDE_SWAPINTERVAL NOT checked against "
                    "Glide's source")
    src = GPCI.parent
    gpci = GPCI.read_text(encoding="latin-1")
    assert 'GLIDE_GETENV("FX_GLIDE_SWAPINTERVAL", -1L)' in _func(gpci, "_GlideInitEnvironment(void)")
    gg = _blank((src / "gglide.c").read_text(encoding="latin-1"))
    swap = gg[gg.index("GR_ENTRY(grBufferSwap, void, (FxU32 swapInterval))"):]
    swap = swap[:swap.index("GR_ENTRY(", 10)]
    assert re.search(r"if \(_GlideRoot\.environment\.swapInterval >= 0\) \{\s*"
                     r"swapInterval = _GlideRoot\.environment\.swapInterval;", swap)


def test_a_glide_that_will_not_load_gives_a_result_the_host_can_parse():
    """2026-12-04: --glide named a DLL the box no longer had, and glidelab
    printed RESULT {"error":"cannot load C:\\Games\\...\\glide3x.dll (126)"} with
    bare backslashes - so the host recorded "unparsable RESULT line" instead of
    the reason. The path is JSON-escaped, and GetLastError is read first."""
    raw = _func(GLIDELAB, "int main(int argc, char **argv)")
    main = _blank(raw)                      # code only: comments and strings blanked
    m = re.search(r'say\("RESULT \{\\"error\\":\\"cannot load %s \(%lu\)\\"\}", (\w+), '
                  r"\(unsigned long\)le\);", raw)
    assert m and m.group(1) == "dll"
    assert main[m.start():m.start() + 4] == "say("              # live code, not a comment
    assert main.index("DWORD le = GetLastError();") < main.index("json_esc(dll, sizeof dll, O.dll);")
    assert "char dll[2 * MAX_PATH + 8];" in main
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - the escaped RESULT NOT run")
    import tempfile
    path = "C:\\Games\\Quake2Complete\\glide3x.dll"
    body = "\n".join((
        "#include <stdio.h>", "#include <string.h>", "#define MAX_PATH 260",
        _func(GLIDELAB, "static const char *json_esc(char *dst, size_t n, const char *s)"),
        "int main(void) {",
        "  char dll[2 * MAX_PATH + 8];",
        f"  json_esc(dll, sizeof dll, {json.dumps(path)});",
        '  printf("RESULT {\\"error\\":\\"cannot load %s (%lu)\\"}\\n", dll, 126UL);',
        "  return 0; }"))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "t.c").write_text(body)
        r = subprocess.run([cc, "-Wall", "-Werror", "-o", str(Path(d) / "t"), str(Path(d) / "t.c")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "t")], capture_output=True, text=True).stdout.strip()
    assert out.startswith("RESULT ")
    assert json.loads(out[len("RESULT "):]) == {"error": f"cannot load {path} (126)"}


SAY_SPEC = re.compile(r"%[-+ #0]*(?:\d+|\*)?(?:\.\d+)?(?:hh|h|ll|l|I64|z)?[diouxXfFeEgGcsp]")


def _lit_end(t, i):
    j = i + 1
    while t[j] != t[i]:
        j += 2 if t[j] == "\\" else 1
    return j


def _say_calls(src):
    """[(line, format, number of arguments after it)] for every say(...) call."""
    code = src
    for m in re.finditer(r"/\*.*?\*/", src, re.S):        # comments only; strings stay
        code = code[:m.start()] + re.sub(r"[^\n]", " ", m.group(0)) + code[m.end():]
    out = []
    for m in re.finditer(r"\bsay\s*\(", code):
        if code[:m.start()].rstrip().endswith("void"):
            continue                                            # the definition
        i = code.index("(", m.start()) + 1
        fmt = []
        while True:
            while code[i].isspace():
                i += 1
            if code[i] != '"':
                break
            j = _lit_end(code, i)
            fmt.append(code[i + 1:j])
            i = j + 1
        depth, args, cur = 0, [], ""
        while True:
            ch = code[i]
            if ch in "\"'":
                j = _lit_end(code, i)
                cur += code[i:j + 1]
                i = j + 1
                continue
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth == 0:
                    break
                depth -= 1
            elif ch == "," and depth == 0:
                if cur.strip():
                    args.append(cur)
                cur = ""
                i += 1
                continue
            cur += ch
            i += 1
        if cur.strip():
            args.append(cur)
        out.append((code.count("\n", 0, m.start()) + 1, "".join(fmt), len(args)))
    return out


def test_every_say_has_an_argument_for_every_conversion():
    """say() is a plain varargs function - no format attribute, so the compiler
    checks none of its RESULT lines; a conversion without its argument prints
    stack garbage into the JSON the host parses (the fill RESULT grew three)."""
    calls = _say_calls(GLIDELAB)
    assert len(calls) > 60
    bad = [(ln, f[:60], len(SAY_SPEC.findall(f.replace("%%", ""))), n) for ln, f, n in calls
           if len(SAY_SPEC.findall(f.replace("%%", ""))) != n]
    assert not bad, bad
    # and the check sees a dropped argument
    mutated = GLIDELAB.replace("O.blend, g_fill_tex, g_fill_zt,", "O.blend, g_fill_tex,", 1)
    assert mutated != GLIDELAB
    assert any(len(SAY_SPEC.findall(f.replace("%%", ""))) != n for _, f, n in _say_calls(mutated))


# ---- glidelab_run.py: the fill cases and --no2ppc ------------------------------------


def _fill_log(**keys):
    res = {"mode": "fill", "opened_hz": 85, "focus_lost": False}
    res.update(keys)
    return ("step: grSstWinOpen\nRESULT " + json.dumps(res, separators=(",", ":")) + "\n").encode()


def test_the_fill_options_are_bounded_and_go_only_where_a_fill_session_is(tmp_path):
    assert glidelab_run.FILL_TEX == tuple(range(int(re.search(r"#define GLIDELAB_MAX_TEX (\d+)",
                                                                  GLIDELAB).group(1)) + 1))
    a, code = _parsed(["h", "fill"])
    assert code == 0 and a.tex == 0 and not (a.zt or a.point or a.no2ppc)
    a, code = _parsed(["h", "fill", "--tex", "2", "--zt", "--point", "--no2ppc"])
    assert code == 0 and (a.tex, a.zt, a.point, a.no2ppc) == (2, True, True, True)
    for argv in (["h", "fill", "--tex", "3"],                     # glidelab.c has no case 3
                 ["h", "bands", "--tex", "1"], ["h", "cycle", "--zt"],
                 ["h", "abandon", "--then", "bands", "--point", "--tex", "1"],
                 ["h", "fill", "--point"]):                       # nothing to sample
        a, code = _parsed(argv)
        assert code == 2 and a is None, argv
    # a fill reached through --then takes them; --no2ppc is every session's
    for argv in (["h", "abandon", "--then", "fill", "--tex", "1", "--zt"],
                 ["h", "bands", "--no2ppc"], ["h", "cycle", "--no2ppc"]):
        a, code = _parsed(argv)
        assert code == 0, argv
    refusal = glidelab_run.fill_option_refusal
    ns = type("NS", (), {})
    assert refusal(ns()) is None                                  # a namespace without them
    n = ns()
    n.mode, n.then, n.tex, n.zt, n.point = "bands", None, 1, False, False
    assert "no fill session" in refusal(n)


def test_the_fill_cases_reach_the_fill_session_and_no2ppc_every_session(tmp_path):
    a = _args(tmp_path, "--tex", "2", "--zt", "--point", "--no2ppc")
    box = FakeBox({FILL_LOG: _fill_log(tex=2, zt=1, point=1, no2ppc=1)})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    cmd = box.timeline[box.at("EXECW")]
    assert cmd.endswith("--cycles 2 --tex 2 --zt --point --no2ppc")
    assert "error" not in res and res["tex"] == 2
    # a bands session of the same run: --no2ppc, none of fill's options
    box = FakeBox({BANDS_LOG: b'RESULT {"mode":"bands","bad_lines":0,"no2ppc":1,"opened_hz":85}\n'})
    res = asyncio.run(glidelab_run.run_mode(box, a, "bands"))
    cmd = box.timeline[box.at("EXECW")]
    assert cmd.endswith("--cycles 2 --no2ppc") and "--tex" not in cmd and "--zt" not in cmd
    assert "error" not in res


@pytest.mark.parametrize("tex", glidelab_run.FILL_TEX)
def test_each_tex_value_reaches_the_fill_command_line_as_asked(tmp_path, tex):
    """--tex N on the host is `--tex N` on glidelab's command line, for every N
    (review 2026-12-04: only 2 was pinned, so a passthrough that dropped or
    rewrote 1 passed the suite and failed only on a box); 0, the flat case,
    is no option at all - the command line of the rows before."""
    a = _args(tmp_path, *(("--tex", str(tex)) if tex else ()))
    box = FakeBox({FILL_LOG: _fill_log(tex=tex, zt=0, point=0, no2ppc=0)})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    toks = box.timeline[box.at("EXECW")].split()
    if tex:
        assert toks.count("--tex") == 1 and toks[toks.index("--tex") + 1] == str(tex)
    else:
        assert "--tex" not in toks
    assert "error" not in res and res["tex"] == tex


def test_a_default_command_line_is_exactly_as_before(tmp_path):
    a = _args(tmp_path)
    box = FakeBox({FILL_LOG: UNTRACED_LOG})
    res = asyncio.run(glidelab_run.run_mode(box, a, "fill"))
    cmd = box.timeline[box.at("EXECW")]
    assert cmd.endswith(r'"C:\vcr\glidelab\glidelab.exe" fill --res 1024x768 --refresh 85 '
                        r"--dll C:\Games\Quake2Complete\glide3x.dll --log C:\vcr\glidelab\fill.log "
                        "--frames 200 --layers 4 --cycles 2")
    assert "error" not in res                  # an older RESULT, nothing new asked: as before
    # glidelab_sweep's own namespace has none of the new attributes
    import glidelab_sweep
    s = glidelab_sweep.Args()
    s.res, s.refresh, s.cfg, s.frames, s.layers, s.cycles = "1024x768", 85, 0, 150, 8, 1
    s.blend, s.origin, s.glide, s.timeout, s.tool, s.pace, s.spare = (
        False, None, glidelab_run.OUR_GLIDE, 180, glidelab_run.VCRCTL, 5.0, None)
    box = FakeBox({FILL_LOG: UNTRACED_LOG})
    res = asyncio.run(glidelab_run.run_mode(box, s, "fill"))
    cmd = box.timeline[box.at("EXECW")]
    assert not re.search(r"--(tex|zt|point|no2ppc)\b", cmd) and "error" not in res


@pytest.mark.parametrize("asked,result,bad", (
    (("--tex", "1"), {}, "tex: asked 1, RESULT None"),                    # an older glidelab.exe
    (("--tex", "1", "--zt"), {"tex": 1, "zt": 0, "point": 0, "no2ppc": 0}, "zt: asked 1, RESULT 0"),
    (("--no2ppc",), {"tex": 0, "zt": 0, "point": 0, "no2ppc": 0}, "no2ppc: asked 1, RESULT 0"),
    ((), {"tex": 1, "zt": 0, "point": 0, "no2ppc": 0}, "tex: asked 0, RESULT 1"),
), ids=("old-exe", "zt-dropped", "no2ppc-dropped", "unasked-case"))
def test_a_result_that_does_not_show_the_case_asked_fails_the_session(monkeypatch, tmp_path, capsys,
                                                                      asked, result, bad):
    a = _args(tmp_path, *asked)
    res = asyncio.run(glidelab_run.run_mode(FakeBox({FILL_LOG: _fill_log(**result)}), a, "fill"))
    assert bad in res["error"] and "rebuild out/glidelab.exe" in res["error"]
    assert res["cleanup"]["gone"]                  # an error: the usual cleanup ran
    assert "GLIDELAB DID NOT APPLY AN OPTION" in capsys.readouterr().out
    argv = ["h", "fill", "--res", "1024x768", "--refresh", "85", "--save-dir", str(tmp_path / "s")]
    assert _main(monkeypatch, tmp_path, FakeBox({FILL_LOG: _fill_log(**result)}), argv + list(asked)) == 1
    # the RESULT that shows it passes
    want = {"tex": 0, "zt": 0, "point": 0, "no2ppc": 0}
    for i, x in enumerate(asked):
        if x == "--tex":
            want["tex"] = int(asked[i + 1])
        elif x.startswith("--"):
            want[x[2:]] = 1
    assert _main(monkeypatch, tmp_path, FakeBox({FILL_LOG: _fill_log(**want)}), argv + list(asked)) == 0


# ---- review 2026-12-04: what the fill cases' review found ------------------------------
# fill_quad drawn through a recording grDrawTriangle (all four vertices - two
# were pinned); the texture slot, which divided by grTexTextureMemRequired's
# answer BEFORE refusing a zero one (now tex_align / tex_slot, run here, and
# do_texmem's identical division with them); --tex's value consumed by
# glidelab's argv loop, compiled and run; and lab_run's mirror of the labs'
# argv loops - a value-taking option it did not know read its VALUE as the
# MODE, so glidelab `cycle --cycles 3 --tex 0` was budgeted as 2 switches, not
# 6, and the EXECW's tree kill could land mid-session and revert a mode unpaced.

PACE_H = (TOOLS / "vcr_pace.h").read_text()
O_STRUCT = re.search(r"static struct \{[^}]*\} O = \{[^}]*\};", GLIDELAB).group(0)


def _cc_or_skip(what):
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip(f"no host C compiler - {what} NOT run")
    return cc


def _build(cc, d, name, body, *flags):
    src, exe = Path(d) / f"{name}.c", Path(d) / name
    src.write_text(body)
    r = subprocess.run([cc, "-Wall", "-Werror", *flags, "-o", str(exe), str(src)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return exe


def test_fill_quad_is_the_window_rectangle_mapped_1to1(tmp_path):
    """fill_quad compiled, with a grDrawTriangle that records what it is
    handed: two triangles that tile 0..w x 0..h exactly (three corners each,
    sharing a diagonal), and at every vertex s = x, t = y, oow 1 and the ooz
    it was given - d3dprobe's 1:1 mapping. One wrong vertex is a --tex row
    that measured another mapping under the same label: its RESULT still says
    tex 1, so the host's echo check cannot see it."""
    cc = _cc_or_skip("fill_quad")
    body = "\n".join((
        "#include <stdio.h>",
        O_STRUCT,
        re.search(r"typedef struct \{ float x, y, ooz, oow, s, t; \} fvtx;", GLIDELAB).group(0),
        "static void rec(const void *a, const void *b, const void *c)",
        "{ const void *v[3] = { a, b, c }; int k;",
        "  for (k = 0; k < 3; k++) { const fvtx *p = v[k];",
        '    printf("%.9g %.9g %.9g %.9g %.9g %.9g\\n", p->x, p->y, p->ooz, p->oow, p->s, p->t); }',
        '  printf("--\\n"); }',
        "static void (*p_grDrawTriangle)(const void *, const void *, const void *) = rec;",
        _func(GLIDELAB, "static void fill_quad(float ooz)"),
        "int main(void) {",
        '  O.w = 1280; O.h = 1024; fill_quad(58981.5f); printf("==\\n");',
        "  O.w = 640; O.h = 480; fill_quad(0.25f);",
        "  return 0; }"))
    out = subprocess.run([str(_build(cc, tmp_path, "q", body))], capture_output=True, text=True,
                         check=True).stdout
    calls = out.split("==\n")
    assert len(calls) == 2, out
    for (w, h, ooz), call in zip(((1280, 1024, 58981.5), (640, 480, 0.25)), calls):
        corners = {(0, 0), (w, 0), (w, h), (0, h)}
        tris = [[tuple(float(x) for x in ln.split()) for ln in t.strip().splitlines()]
                for t in call.split("--\n") if t.strip()]
        assert len(tris) == 2 and all(len(t) == 3 for t in tris), call
        for x, y, z, oow, s, t in (v for tri in tris for v in tri):
            assert (s, t, oow, z) == (x, y, 1.0, ooz), (w, h, (x, y, z, oow, s, t))
            assert (x, y) in corners, (w, h, (x, y))
        a, b = ({v[:2] for v in tri} for tri in tris)
        shared = sorted(a & b)
        assert len(a) == len(b) == 3 and a | b == corners and len(shared) == 2, (a, b)
        (x0, y0), (x1, y1) = shared
        assert x0 != x1 and y0 != y1, shared   # a diagonal: no overlap, no gap


def test_a_texture_slot_refuses_a_zero_size_before_it_divides_by_it(tmp_path):
    """tex_align / tex_slot compiled and run. fill's room check once stood
    AFTER `(a + need - 1) / need * need`, so a Glide that sized the checker at
    0 bytes was an integer-divide crash with no RESULT, not the refusal the
    check meant; do_texmem divided the same way. Both go through the helpers
    now, which refuse first - and refuse an address the rounding would wrap."""
    st = _blank(_func(GLIDELAB, "static int fill_cases_state(void)"))
    assert "if (!tex_slot(lo, hi, need, &a)) {" in st and "/ need" not in st
    tm = _blank(_func(GLIDELAB, "static int do_texmem(void)"))
    assert tm.index("if (!tex_align(lo, need, &lo)) {") < tm.index("/ need")
    # a RESULT error (blanked here) and rc 9; main's paced close takes the board
    assert re.search(r"if \(!tex_align\(lo, need, &lo\)\) \{\s*say\([^;]*\);\s*free\(fb\);\s*"
                     r"return 9;\s*\}", tm)
    assert _blank(GLIDELAB).count("/ need * need") == 1         # tex_align's, after its check
    cc = _cc_or_skip("tex_align / tex_slot")
    body = "\n".join((
        "#include <stdio.h>",
        "typedef unsigned int FxU32;",                            # 32 bits, as on the box
        _func(GLIDELAB, "static int tex_align(FxU32 lo, FxU32 need, FxU32 *at)"),
        _func(GLIDELAB, "static int tex_slot(FxU32 lo, FxU32 hi, FxU32 need, FxU32 *at)"),
        "static void s(const char *k, FxU32 lo, FxU32 hi, FxU32 need)",
        "{ FxU32 at = 0x5a5a5a5au; int ok = tex_slot(lo, hi, need, &at);",
        '  printf("%s=%d:%08x\\n", k, ok, at); }',
        "static void al(const char *k, FxU32 lo, FxU32 need)",
        "{ FxU32 at = 0x5a5a5a5au; int ok = tex_align(lo, need, &at);",
        '  printf("%s=%d:%08x\\n", k, ok, at); }',
        "int main(void) {",
        '  s("base", 0, 0x1ffff8, 0x20000); s("unaligned", 8, 0x1ffff8, 0x20000);',
        '  s("aligned", 0x40000, 0x1ffff8, 0x20000); s("exact", 0, 0x20000, 0x20000);',
        '  s("need0", 0, 0x1ffff8, 0); s("small", 0, 0x1ffff, 0x20000);',
        '  s("past", 0x1e0001, 0x1ffff8, 0x20000); s("maxzero", 0, 0, 0x20000);',
        '  s("wrap", 0xfffe0001u, 0xffffffffu, 0x20000);',
        '  al("a_need0", 5, 0); al("a_top", 0xffffffffu, 1); al("a_wrap", 0xffffffffu, 2);',
        '  al("a_up", 0x20001, 0x20000);',
        "  return 0; }"))
    r = subprocess.run([str(_build(cc, tmp_path, "slot", body))], capture_output=True, text=True)
    assert r.returncode == 0, f"died ({r.returncode}) - a division by a zero size? {r.stderr}"
    got = dict(ln.split("=", 1) for ln in r.stdout.splitlines())
    untouched = "0:5a5a5a5a"
    assert got == {"base": "1:00000000", "unaligned": "1:00020000", "aligned": "1:00040000",
                   "exact": "1:00000000",
                   # refused, and nothing stored: no size, no room, aligned up past
                   # the top (hi - a would wrap and read as room), grTexMaxAddress's
                   # 0 for a lost context, a rounding past 4 GB
                   "need0": untouched, "small": untouched, "past": untouched,
                   "maxzero": untouched, "wrap": untouched,
                   "a_need0": untouched, "a_top": "1:ffffffff", "a_wrap": untouched,
                   "a_up": "1:00040000"}


def _glidelab_argv_harness():
    """glidelab.c's argv loop exactly as main() has it, with what it uses:
    main's own declarations, O, the file-scope variables the loop names, the
    static functions it calls (parse_trace, parse_tex, vcr_pace.h's --pace
    parse) - and a print of what it read."""
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    decls = main[main.index("{") + 1:main.index("SetErrorMode(")]
    loop = _block(main, main.index("for (i = 1; i < argc; i++) {"))
    used = set(re.findall(r"\bg_\w+", _blank(loop)))
    statics = [ln for ln in re.findall(r"^static [^({\n]*;.*$", GLIDELAB, re.M)
               if used & set(re.findall(r"\bg_\w+", ln.split(";")[0]))]
    fns = []
    for name in sorted(set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", _blank(loop)))):
        for src in (GLIDELAB, PACE_H):
            m = re.search(rf"^static [^\n(]*\b{name}\([^\n]*\)[ \t]*$", src, re.M)
            if m:
                fns.append(_func(src[m.start():], m.group(0).rstrip()))
                break
    shows = (("mode", "%s", "O.mode"), ("res", "%s", "O.res"), ("hz", "%d", "O.hz"),
             ("cfg", "%d", "O.cfg"), ("cycles", "%d", "O.cycles"), ("frames", "%d", "O.frames"),
             ("layers", "%d", "O.layers"), ("dll", "%s", "O.dll"), ("lower", "%d", "O.lower"),
             ("trace", "%d", "O.trace"), ("tex", "%d", "g_fill_tex"), ("zt", "%d", "g_fill_zt"),
             ("point", "%d", "g_fill_point"), ("no2ppc", "%d", "g_no2ppc"),
             ("jitter", "%d", "g_aa_jitter_zero"),
             ("maplog", "%s", 'g_maplog ? g_maplog : "(null)"'),
             ("bad_tex", "%s", 'bad_tex ? bad_tex : "(null)"'),
             ("bad_trace", "%s", 'bad_trace ? bad_trace : "(null)"'),
             ("bad_pace", "%s", 'bad_pace ? bad_pace : "(null)"'), ("log", "%s", "g_logpath"))
    return "\n".join([
        "#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>",
        "typedef void *HWND, *HMODULE; typedef unsigned int FxU32; typedef unsigned long DWORD;",
        "#define MAX_PATH 260",
        *re.findall(r"^#define GLIDELAB_\w+ .*$", GLIDELAB, re.M),
        re.search(r"^#define VCR_PACE_MAX_MS .*$", PACE_H, re.M).group(0),
        "static DWORD g_vcr_pace_ms = 3000;",
        O_STRUCT, *statics, *fns,
        "int main(int argc, char **argv)", "{", decls, loop,
        *(f'    printf("{k}={f}\\n", {e});' for k, f, e in shows),
        "    return 0;", "}"])


@pytest.fixture(scope="module")
def glidelab_argv(tmp_path_factory):
    """glidelab's argv loop, compiled: run(argv) -> {what it read}."""
    cc = _cc_or_skip("glidelab's argv loop")
    exe = _build(cc, tmp_path_factory.mktemp("argv"), "argv", _glidelab_argv_harness(),
                 "-Wno-unused-variable", "-Wno-unused-but-set-variable")

    def run(argv):
        out = subprocess.run([str(exe), *argv], capture_output=True, text=True, check=True).stdout
        return dict(ln.split("=", 1) for ln in out.splitlines())
    return run


def test_glidelab_consumes_the_tex_value_and_never_reads_it_as_the_mode(glidelab_argv):
    """`--tex 1` is one option, not --tex and a mode called "1": a loop that
    left the value behind made every textured fill session `glidelab 1` - one
    the fill-options refusal then turns away on the box (review 2026-12-04)."""
    def read(*argv):
        r = glidelab_argv(list(argv))
        return r["mode"], r["tex"], r["bad_tex"]
    assert read("cycle") == ("cycle", "0", "(null)")
    assert read("fill", "--tex", "1") == ("fill", "1", "(null)")
    assert read("bands", "--tex", "2") == ("bands", "2", "(null)")
    assert read("--tex", "0", "fill") == ("fill", "0", "(null)")
    # a refused value is consumed as well: never stored, never the mode
    assert read("fill", "--tex", "9") == ("fill", "0", "9")
    assert read("fill", "--tex", "--zt") == ("fill", "0", "--zt")
    assert glidelab_argv(["fill", "--tex", "--zt"])["zt"] == "0"   # the option it ate: not applied
    assert read("fill", "--tex") == ("fill", "0", "")              # nothing after it: refused
    r = glidelab_argv(["fill", "--zt", "--point", "--no2ppc", "--tex", "1", "--res", "1024x768"])
    assert (r["mode"], r["zt"], r["point"], r["no2ppc"], r["tex"], r["res"]) == \
        ("fill", "1", "1", "1", "1", "1024x768")


def _atoi(s):
    """C's atoi, to compare what the two read."""
    m = re.match(r"\s*([+-]?\d+)", s)
    return int(m.group(1)) if m else 0


def test_lab_run_reads_a_glidelab_command_line_as_glidelab_does(glidelab_argv):
    """lab_run plans the switches and sizes the EXECW from the mode, --cycles,
    --res and --refresh it reads off the lab's command line (lab_argv). Every
    option of glidelab's argv loop - followed by a value it takes, one it
    refuses, an option where the value should be, and by nothing - read by
    the loop itself (compiled) and by lab_argv: the same four answers."""
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    loop = _block(main, main.index("for (i = 1; i < argc; i++) {"))
    opts = sorted(set(re.findall(r'!strcmp\(a, "(--[\w-]+)"\)', loop)))
    assert {"--tex", "--trace", "--aa-jitter", "--maplog", "--cycles", "--res",
            "--refresh"} <= set(opts)
    vectors = [[]] + [vec for o in opts for vec in
                      [["cycle", o, v, "--cycles", "3", "--res", "1024x768"]
                       for v in ("3", "zero", "-1", "", "--res")]
                      + [["cycle", "--res", "1024x768", o]]]
    bad = []
    for vec in vectors:
        c, p = glidelab_argv(vec), lab_run.lab_argv("glidelab", vec)
        want = (c["mode"], c["res"], int(c["hz"]), int(c["cycles"]))
        got = (p["mode"], p["--res"], _atoi(p["--refresh"]), _atoi(p["--cycles"]))
        if got != want:
            bad.append(f"  {vec}: glidelab (mode, res, Hz, cycles) {want}, lab_run {got}")
    assert not bad, ("lab_run.VALUE_OPTS / VALUE_IF read these otherwise than glidelab.c's "
                     "argv loop:\n" + "\n".join(bad))
    # the case the review found, planned as glidelab will run it
    for extra in (["--tex", "0"], ["--trace", "1"], ["--aa-jitter", "zero"],
                  ["--maplog", r"C:\vcr\glidelab\m.log"]):
        sw, _, _, why = lab_run.lab_plan("glidelab", ["cycle", "--cycles", "3"] + extra)
        assert why is None and sw == glidelab_run.glide_switches("cycle", 3) == 6, extra


def _value_options(src):
    """{option: whether it takes the next argument}, read off a lab's argv loop
    (`... && v) { ...; i++; }`, or gdilab's `argv[++i]`)."""
    main = _func(src, "int main(int argc, char **argv)")
    loop = _block(main, main.index("for (i = 1; i < argc; i++) {"))
    found = list(re.finditer(r'!strcmp\((?:a|argv\[i\]), "(--[\w-]+)"\)', loop))
    out = {}
    for m, nxt in zip(found, found[1:] + [None]):
        branch = _blank(loop[m.start():nxt.start() if nxt else len(loop)])
        out[m.group(1)] = bool(re.search(r"\bi\+\+|argv\[\+\+i\]", branch))
    return out


@pytest.mark.parametrize("lab", sorted(lab_run.LABS))
def test_lab_run_knows_every_option_of_every_lab_that_takes_a_value(lab):
    """lab_run's table of value-taking options covers each lab it runs: one
    missing reads its value as the MODE (glidelab's --tex, --trace,
    --aa-jitter and --maplog; d3dprobe's --fill, --tex, --minify, --zfmt;
    ddlab's --src, --work-us, --zbits were), and a switch listed there would
    swallow the mode after it."""
    opts = _value_options((TOOLS / f"{lab}.c").read_text())
    assert opts and any(opts.values()), lab
    wrong = [f"{o} {'takes a value - add it to VALUE_OPTS (or VALUE_IF)' if takes else 'is a switch - take it out of VALUE_OPTS / VALUE_IF'}"
             for o, takes in opts.items()
             if takes != (o in lab_run.VALUE_OPTS or o in lab_run.VALUE_IF)]
    assert not wrong, f"lab_run.py does not mirror {lab}.c's argv loop: {wrong}"


def test_every_entry_of_lab_runs_table_is_a_value_option_of_some_lab():
    takes = {}
    for lab in lab_run.LABS:
        for o, t in _value_options((TOOLS / f"{lab}.c").read_text()).items():
            takes.setdefault(o, set()).add(t)
    # a switch in one lab and a value in another: one table cannot mirror both
    assert not [o for o, t in takes.items() if len(t) > 1], takes
    stale = [o for o in (*lab_run.VALUE_OPTS, *lab_run.VALUE_IF) if takes.get(o) != {True}]
    assert not stale, f"lab_run lists options no lab reads with a value: {stale}"
    # the conditional two are glidelab's (their conditions: the compiled loop above)
    gl = _value_options(GLIDELAB)
    assert set(lab_run.VALUE_IF) == {"--aa-jitter", "--maplog"} and all(gl[o] for o in lab_run.VALUE_IF)
