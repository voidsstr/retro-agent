"""Quake II loads its renderer ONCE per start, with the driver the launcher asked for.

Quake II 3.20 (qcommon/common.c Qcommon_Init, client/cl_main.c CL_Init) starts in this order:

  1. the +set arguments (Cbuf_AddEarlyCommands), exec config.cfg, the +set arguments again;
  2. CL_Init -> VID_Init loads ref_<vid_ref>.dll; ref_gl's R_Init loads gl_driver
     (QGL_Init) and R_SetMode clears the gl_mode and vid_fullscreen modified flags;
  3. CL_Init -> FS_ExecAutoexec: autoexec.cfg, which execs fleetkey.cfg and fleetres.cfg;
  4. the other + commands (Cbuf_AddLateCommands: +exec bench.cfg, +connect ...);
  5. each frame: ref_gl's R_BeginFrame turns a MODIFIED gl_mode or vid_fullscreen into a
     vid_ref reload, and VID_CheckChanges reloads the renderer - with gl_driver as it is THEN.

Cvar_Set (qcommon/cvar.c) marks a cvar modified whenever the value changes, so a gl_mode that
autoexec.cfg sets to 6 and fleetres.cfg puts back is still marked, and the renderer loads twice.
That is what the committed bench logs show: every Quake II start on .124 at a mode other than
1024x768 loaded ref_gl.dll twice, each at 1024x768 once (test_the_model_is_what_the_v5_logs_show).

The fix (scripts/fleet/stage-fleetres.py, Q2_GL_START and q2_renderer_autoexec) has two halves
that only work together: every launcher carries the renderer on its command line, and the staged
autoexec.cfg sets none of it. Without the first half, removing the second reload would leave a
launcher drawing with whatever the last run saved in config.cfg - the late-driver bug the Win98
build VM measured on 2026-12-20 (test_win9x_voodoo.py, test_v2run_proves_its_driver.py).
"""
import importlib.util
import os
import re
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = "/mnt/retro-share/Files/Games-Library"
_share = pytest.mark.skipif(not os.path.isdir(LIB),
                            reason="staged library not mounted at %s - the share "
                                   "side was NOT checked" % LIB)


def _load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, *path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sf = _load("stage_fleetres_q2once", "scripts", "fleet", "stage-fleetres.py")
w9 = _load("stage_win9x_q2once", "scripts", "fleet", "stage-win9x.py")
lp = _load("lanparty_q2once", "scripts", "fleet", "lanparty.py")


# --- the model --------------------------------------------------------------------

def _commands(text):
    """A cfg's commands as token lists: // comments dropped, ';' splits outside quotes."""
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        code = sf.split_comment(line)[0]
        cur, q = [], 0
        for c in code + ";":
            if c == '"':
                q += 1
            if c == ";" and q % 2 == 0:
                toks = re.findall(r'"([^"]*)"|(\S+)', "".join(cur))
                toks = [a or b for a, b in toks]
                if toks:
                    out.append(toks)
                cur = []
                continue
            cur.append(c)
    return out


def _args(cmdline):
    """(early +set pairs, late + commands) - Cbuf_AddEarlyCommands / Cbuf_AddLateCommands.
    A late command runs from its '+' to the next '+' or '-'; the +sets are not run again."""
    early = re.findall(r"\+set (\S+) (\S+)", cmdline)
    late = []
    for m in re.finditer(r"\+([^+\-]*)", cmdline):
        toks = m.group(1).split()
        if toks and toks[0].lower() != "set":
            late.append(toks)
    return early, late


DEFAULTS = {"vid_ref": "soft", "gl_driver": "opengl32", "gl_mode": "3", "sw_mode": "0",
            "vid_fullscreen": "0"}


def q2_start(cmdline, config_cfg="", autoexec="", fleetres="", late_files=None, unloadable=()):
    """The renderer loads of one Quake II 3.20 start: a list of (ref, gl_driver, mode), one per
    ref_*.dll load, with ref_soft's in-place mode changes as ("soft-mode", None, mode). A gl_driver
    in `unloadable` fails R_Init ("gl-failed"), and VID_CheckChanges falls back to the software
    refresh in the same pass - what a saved 3dfxgl does on a card with no Glide. ref_soft also re-sets
    its mode in place at its first frame (VID_CheckChanges marks vid_fullscreen before every load);
    that is the engine's own and loads no DLL, so it is not modelled."""
    cv, mod = dict(DEFAULTS), {k: True for k in DEFAULTS}
    files = dict(late_files or {})
    files["fleetres.cfg"] = fleetres

    def cset(name, value):
        name = name.lower()
        if cv.get(name) != value:
            cv[name] = value
            mod[name] = True

    def run(text, depth=0):
        for t in _commands(text):
            c = t[0].lower()
            if c == "set" and len(t) >= 3:
                cset(t[1], t[2])
            elif c == "exec" and len(t) >= 2 and depth < 4:
                run(files.get(t[1].lower(), ""), depth + 1)
            elif c in cv and len(t) >= 2:          # Cvar_Command: "vid_ref soft_real"
                cset(c, t[1])

    early, late = _args(cmdline)
    for k, v in early:
        cset(k, v)
    run(config_cfg)
    for k, v in early:
        cset(k, v)

    loads = []

    def load():
        mod["vid_ref"] = False
        if cv["vid_ref"] == "gl" and cv["gl_driver"] in unloadable:
            loads.append(("gl-failed", cv["gl_driver"], cv["gl_mode"]))
            cv["vid_ref"] = "soft"                  # Cvar_Set("vid_ref", "soft"), loaded at once
        if cv["vid_ref"] == "gl":
            loads.append(("gl", cv["gl_driver"], cv["gl_mode"]))
            mod["gl_mode"] = mod["vid_fullscreen"] = False
        else:
            loads.append((cv["vid_ref"], None, cv["sw_mode"]))
            mod["sw_mode"] = mod["vid_fullscreen"] = False

    load()                                          # VID_Init
    run(autoexec)                                   # FS_ExecAutoexec
    for t in late:                                  # Cbuf_AddLateCommands
        run(" ".join('"%s"' % x if " " in x else x for x in t))
    for _ in range(3):                              # frames: R_BeginFrame, VID_CheckChanges
        if cv["vid_ref"] == "gl" and loads[-1][0] == "gl":
            if mod["gl_mode"] or mod["vid_fullscreen"]:
                mod["vid_ref"] = True
        elif loads[-1][0] != "gl" and (mod["sw_mode"] or mod["vid_fullscreen"]):
            if not mod["vid_ref"]:
                loads.append(("soft-mode", None, cv["sw_mode"]))
                mod["sw_mode"] = mod["vid_fullscreen"] = False
        if mod["vid_ref"]:
            load()
    return loads


# --- the autoexec.cfg the share carried until 2026-12-20, from the generator's own record --

OLD_AUTOEXEC = "\n".join(
    sf.Q2_VIDINIT_OLD + ['set vid_fullscreen "1"', 'bind F11 "screenshot"', ""]
    + [sf.Q2_RENDERER_HEAD_OLD,
       '// Quake II defaults to vid_ref "soft" at 320x240 when nothing says otherwise,',
       'set vid_ref "gl"', 'set gl_driver "opengl32"',
       'set gl_mode "6"                 // 1024x768 (4 = 800x600, 3 = 640x480)',
       'set vid_fullscreen "1"', "", "exec fleetkey.cfg", "exec fleetres.cfg", ""])
NEW_AUTOEXEC = sf.q2_renderer_autoexec(OLD_AUTOEXEC)

# What another start can leave in config.cfg: nothing (a fresh box), the bench's drivers on
# .124 (our ICD beside the exe, AmigaMerlin's in system32), the V2 box's MiniGL and 3dfx ICD,
# Microsoft's software GL at another mode, a software start, a windowed start.
SAVED = ["",
         'set vid_ref "gl"\nset gl_driver "retrogl"\nset gl_mode "6"\nset vid_fullscreen "1"',
         'set vid_ref "gl"\nset gl_driver "3dfxogl"\nset gl_mode "3"\nset vid_fullscreen "1"',
         'set vid_ref "gl"\nset gl_driver "3dfxgl"\nset gl_mode "3"\nset vid_fullscreen "1"',
         'set vid_ref "gl"\nset gl_driver "3dfxvgl"\nset gl_mode "3"\nset vid_fullscreen "1"',
         'set vid_ref "gl"\nset gl_driver "opengl32"\nset gl_mode "4"\nset vid_fullscreen "1"',
         'set vid_ref "soft"\nset sw_mode "3"\nset vid_fullscreen "1"',
         'set vid_ref "gl"\nset gl_driver "opengl32"\nset gl_mode "6"\nset vid_fullscreen "0"']
FR_Q2WIDE = ["3", "6", "8", "9"]        # what FLEETRES.BAT hands the XP launchers per box


def _xp_fleetres(mod, wide):
    """The fleetres.cfg an XP launcher writes (q2_cfg), with FLEETRES's value filled in."""
    out = []
    for line in sf.q2_cfg(mod):
        m = re.match(r'>>?\s*"%~dp0[^"]+" echo (.*)$', line)
        if m and not m.group(1).startswith("//"):
            out.append(m.group(1).replace("%FR_Q2WIDE%", wide))
    return "\n".join(out)


def _fleetres_of(bat, moddir):
    """The fleetres.cfg a launcher writes, from its own echo lines - cmd.exe's prefix redirection
    ('>>"%~dp0baseq2\\fleetres.cfg" echo set ...') and COMMAND.COM's suffix form
    ('echo set ... >> baseq2\\fleetres.cfg') both. Comment lines carry no setting."""
    out, tgt = [], r'"?(?:%%~dp0)?%s\\fleetres\.cfg"?' % moddir
    for line in bat.replace("\r\n", "\n").split("\n"):
        m = (re.match(r'^>>?\s*%s\s+echo (set .*)$' % tgt, line)
             or re.match(r'^echo (set .*?)\s*>>?\s*%s$' % tgt, line))
        if m:
            out.append(m.group(1))
    return "\n".join(out)


XP = [("baseq2", ""), ("xatrix", " +set game xatrix"), ("rogue", " +set game rogue"),
      ("ctf", " +set game ctf")]


# --- the model is what the hardware measured ------------------------------------------------

V5 = os.path.join(REPO, "voodoo-cleanroom", "vcr-kmd", "evidence")
V5_LOGS = [  # (committed bench log, gl_mode it ran at) - all with the OLD staged autoexec.cfg
    ("perf_1215/matrix_noaa/q2_640x16/quake2-retrogl_640x480_16_cfg5.log", "3"),
    ("perf_1215/aa_rounds/passB_cfg5/q2_640x16_c16/quake2-retrogl_640x480_16_cfg5.log", "3"),
    ("perf_1216/glide094/ab_quake/q2_x86_640_b/quake2-allours_640x480_32_cfg5.log", "3"),
    ("perf_1220/ubcolor/gate/round_q2/q2_off/quake2-retrogl_1024x768_16_cfg5.log", "6"),
]


def test_the_model_is_what_the_v5_logs_show():
    """v56k_bench's Quake II start (scripts/benchmarks/v56k_bench.py launch_bat + fleetres_cfg):
    the renderer on the command line AND in fleetres.cfg, and still two loads at 640x480 - the
    old autoexec.cfg's gl_mode 6 marked the mode changed. At 1024x768 (mode 6) it changed
    nothing, and the renderer loaded once."""
    for rel, mode in V5_LOGS:
        path = os.path.join(V5, rel)
        if not os.path.exists(path):
            pytest.skip("%s not in this checkout" % rel)
        loads = len(re.findall(r"------- Loading ref_gl\.dll -------", open(path, encoding="latin-1").read()))
        line = ("+set basedir C:\\Games\\Quake2Complete +set vid_ref gl +set gl_driver retrogl "
                "+set gl_mode %s +set gl_bitdepth 16 +set vid_fullscreen 1 +set logfile 2 "
                "+exec bench.cfg" % mode)
        fr = ('set gl_mode "%s"\nset gl_bitdepth "16"\nset gl_driver "retrogl"\n'
              'set vid_ref "gl"\nset vid_fullscreen "1"' % mode)
        model = q2_start(line, SAVED[1], OLD_AUTOEXEC, fr, {"bench.cfg": 'set timedemo "1"'})
        assert len(model) == loads, (rel, model, loads)
        assert all(x == ("gl", "retrogl", mode) for x in model)
        # with the new autoexec.cfg the same start loads once
        assert q2_start(line, SAVED[1], NEW_AUTOEXEC, fr) == [("gl", "retrogl", mode)]


# The evidence recorded before the fix reached .124. A Quake II run after that loads once at
# every mode, so a walk of ALL the evidence would fail on the first new log - this list is closed.
PRE_FIX_DIRS = ("clock_oc_1001", "perf_1215", "perf_1216", "perf_1219", "perf_1220/asmquake",
                "perf_1220/trilist", "perf_1220/ubcolor", "silicon", "v5-7_q2_allours",
                "v5-7_q2_allours_guard")


E240 = os.path.join(REPO, "docs", "evidence", "2026-12-20-q2-renderer-once")


def _refs(log):
    return len(re.findall(r"------- Loading ref_\w+\.dll -------", open(log, encoding="latin-1").read()))


def _planted(name):
    """q2xpcheck.py's planted config.cfg for one --saved state."""
    sys.path.insert(0, os.path.join(E240, "tools"))
    import q2xpcheck
    return q2xpcheck.planted(name).decode("ascii")


# What FAVAPPLY put back on .240 at every launch until the favourites agent was fixed: the OLD
# autoexec.cfg plus the favourites block, staged before the library fix (favs_revert/README.md).
REVERTED = os.path.join(E240, "favs_revert", "box_baseq2_autoexec.cfg")


def _autoexec(which):
    if which == "reverted":
        return open(REVERTED, encoding="latin-1").read()
    return OLD_AUTOEXEC if which == "old" else NEW_AUTOEXEC


@pytest.mark.parametrize("label,saved,line,auto,unloadable,want", [
    # the launcher and autoexec.cfg .240 carried until 2026-12-20, at its 1080p panel's mode 9
    ("before_typical", "typical", " +set gl_mode 9", "old", (), [("gl", "opengl32", "9")] * 2),
    ("before_wrongdriver", "wrongdriver", " +set gl_mode 9", "old", ("3dfxgl",),
     [("gl-failed", "3dfxgl", "9"), ("soft", None, "0"), ("gl", "opengl32", "9")]),
    # the fixed launcher with the autoexec FAVAPPLY put back: the driver choice holds, but the
    # reverted gl_mode 6 still reloads the renderer
    ("after_typical", "typical", "new", "reverted", (), [("gl", "opengl32", "9")] * 2),
    ("after_wrongdriver", "wrongdriver", "new", "reverted", ("3dfxgl",),
     [("gl", "opengl32", "9")] * 2),
    ("after_soft", "soft", "new", "reverted", (), [("gl", "opengl32", "9")] * 2),
    # the fixed launcher and autoexec.cfg once the favourites agent stopped reverting it
    ("fixed_typical", "typical", "new", "new", (), [("gl", "opengl32", "9")]),
    ("fixed_wrongdriver", "wrongdriver", "new", "new", ("3dfxgl",), [("gl", "opengl32", "9")]),
    ("fixed_soft", "soft", "new", "new", (), [("gl", "opengl32", "9")]),
])
def test_the_model_is_what_240_shows(label, saved, line, auto, unloadable, want):
    """.240 (Radeon X1950 Pro, a 1080p panel), started from the staged launcher with q2xpcheck.py.
    The old launcher reached opengl32 only through the reload - after a saved 3dfxgl it fell to
    software at 320x240 first - and the fixed one loads opengl32 once whatever was saved."""
    log = os.path.join(E240, "qconsole_%s.log" % label)
    assert os.path.exists(log) or not label.startswith(("before_", "after_")), label
    if not os.path.exists(log):
        pytest.skip("%s not measured in this checkout" % label)
    if line == "new":
        line = sf._q2gl_start().replace("%FR_Q2WIDE%", "9")[len('start "" quake2.exe'):]
    model = q2_start(line, _planted(saved), _autoexec(auto),
                     _xp_fleetres("baseq2", "9"), unloadable=unloadable)
    assert model == want
    assert _refs(log) == len(model), (label, _refs(log), model)
    text = open(log, encoding="latin-1").read()
    assert re.findall(r"^\.\.\.setting mode (\d+): (\d+) (\d+) FS", text, re.M)[-1] == ("9", "1920", "1080")
    assert ('could not load "3dfxgl"' in text) == ("gl-failed" in [m[0] for m in model])


@pytest.mark.parametrize("mode", ["3", "4", "5", "6", "7", "8", "9"])
def test_the_reverted_autoexec_reloads_at_every_mode_but_6(mode):
    """The bisect that found it: quake2.exe started DIRECTLY (no launcher, so no FAVAPPLY) on the
    reverted autoexec, with fleetres.cfg asking for each mode. Its `set gl_mode "6"` is the reload:
    one load at mode 6, two at every other mode - on the box and in the model."""
    log = os.path.join(E240, "qconsole_bisect_mode%s.log" % mode)
    assert os.path.exists(log), log
    line = "+set vid_ref gl +set gl_driver opengl32 +set gl_mode %s +set vid_fullscreen 1" % mode
    fleetres = 'set gl_mode "%s"\nset vid_fullscreen "1"\n' % mode
    model = q2_start(line, _planted("typical"), _autoexec("reverted"), fleetres)
    assert len(model) == (1 if mode == "6" else 2), model
    assert _refs(log) == len(model), (mode, _refs(log), model)
    # and the stock tree's own default.cfg says nothing about the mode - only the autoexec does
    assert 'set gl_mode "6"' in _autoexec("reverted")
    assert "gl_mode" not in "".join(l for l in NEW_AUTOEXEC.splitlines(True)
                                    if not l.lstrip().startswith("//"))


def test_every_committed_v5_log_splits_by_mode_6():
    """All the pre-fix bench logs, not just the four above: one load at 1024x768, two at every
    other mode - the cut the model predicts, and no other. 121 and 43 logs when this was written."""
    seen = {1: 0, 2: 0}
    walk = [os.walk(os.path.join(V5, d)) for d in PRE_FIX_DIRS if os.path.isdir(os.path.join(V5, d))]
    for root, _, names in (x for w in walk for x in w):
        for n in names:
            if not re.match(r"quake2-[a-z]+_\d+x\d+_\d+_cfg\d+\.log$", n):
                continue
            text = open(os.path.join(root, n), encoding="latin-1").read()
            loads = re.findall(r"^\.\.\.setting mode (\d+):", text, re.M)
            if not loads:
                continue                    # a run that never opened the renderer
            n_loads = len(re.findall(r"------- Loading ref_gl\.dll -------", text))
            assert n_loads == (1 if loads[0] == "6" else 2), (root, n, loads)
            seen[n_loads] += 1
    if not (seen[1] or seen[2]):
        pytest.skip("no committed Quake II bench logs in this checkout")
    assert seen[1] >= 121 and seen[2] >= 43, seen


# --- the fix --------------------------------------------------------------------------------

def test_the_transform_removes_the_renderer_and_only_the_renderer():
    lines = [l for l in NEW_AUTOEXEC.split("\n")]
    live = [sf._live(l) for l in lines if sf._live(l)]
    assert not [l for l in live if re.match(r"(?i)set\s+(vid_ref|gl_driver|gl_mode)\b", l)]
    assert live.count('set vid_fullscreen "1"') == 1
    assert live[-2:] == ["exec fleetkey.cfg", "exec fleetres.cfg"]
    assert 'bind F11 "screenshot"' in live
    assert sf.q2_renderer_autoexec(NEW_AUTOEXEC) == NEW_AUTOEXEC, "not idempotent"
    assert not any(sf.comment_semicolons(l) for l in lines)
    assert "BEFORE VID_Init" not in NEW_AUTOEXEC and "before VID_Init, so these" not in NEW_AUTOEXEC


@pytest.mark.parametrize("wide", FR_Q2WIDE)
@pytest.mark.parametrize("cfg", SAVED)
@pytest.mark.parametrize("moddir,gameset", XP)
def test_every_xp_launcher_loads_opengl32_once(moddir, gameset, cfg, wide):
    line = sf._q2gl_start(gameset).replace("%FR_Q2WIDE%", wide)
    assert line.startswith('start "" quake2.exe')
    loads = q2_start(line[len('start "" quake2.exe'):], cfg, NEW_AUTOEXEC, _xp_fleetres(moddir, wide))
    assert loads == [("gl", "opengl32", wide)]


@pytest.mark.parametrize("moddir,gameset", XP)
def test_both_halves_are_needed(moddir, gameset):
    """The old XP start line named only the mode. With the old autoexec it reloaded at every
    mode but 6 - and that reload was what brought in opengl32; at mode 6 it drew with the saved
    driver. With the new autoexec and the old line it would draw with the saved driver always."""
    old = gameset + " +set gl_mode %s"
    amiga = SAVED[2]                        # a 3dfxogl bench run's config.cfg on .124
    assert q2_start(old % "9", amiga, OLD_AUTOEXEC, _xp_fleetres(moddir, "9")) == [
        ("gl", "3dfxogl", "9"), ("gl", "opengl32", "9")]
    assert q2_start(old % "6", amiga, OLD_AUTOEXEC, _xp_fleetres(moddir, "6")) == [
        ("gl", "3dfxogl", "6")]
    assert q2_start(old % "9", amiga, NEW_AUTOEXEC, _xp_fleetres(moddir, "9")) == [
        ("gl", "3dfxogl", "9")]
    # the first frame of a fresh box: software 320x240, then GL - the old line's other cost
    assert q2_start(old % "9", "", OLD_AUTOEXEC, _xp_fleetres(moddir, "9"))[0] == ("soft", None, "0")


def test_the_xp_repair_pair_is_idempotent():
    """repair() replaces OLD with NEW when OLD is present and skips when NEW is: OLD must not
    sit inside NEW, or every run would add the renderer again."""
    for name, pairs in sf.TITLES["Quake2Complete"]["fix"].items():
        old, new = pairs[-1]
        assert old not in new, name
        assert sf.Q2_GL_START in new and "+set vid_fullscreen 1" in new, name
        fresh = sf.TITLES["Quake2Complete"]["launchers"][name]["sub"][1]
        assert fresh == new, name


@pytest.mark.parametrize("cfg", SAVED)
@pytest.mark.parametrize("name,moddir", [("Play Quake II - The Reckoning - Voodoo.bat", "xatrix"),
                                         ("Play Quake II - Ground Zero - Voodoo.bat", "rogue")])
def test_the_win9x_pack_launchers_load_the_minigl_once(name, moddir, cfg):
    """stage-win9x.py's pack launchers already carried the renderer on the line; the old pack
    autoexec.cfg still reloaded it (mode 3 -> 6 -> 3). Now once, the MiniGL, 640x480."""
    text = w9.QUAKE2COMPLETE["bats"][name].replace("\r\n", "\n")
    run = [l for l in text.split("\n") if l.startswith("start /w quake2.exe")]
    assert len(run) == 1
    fr = "\n".join(m.group(1) for m in (re.match(r'^echo (set \S+ "[^"]*") ?>>%s\\fleetres\.cfg$'
                                                 % moddir, l) for l in text.split("\n")) if m)
    line = run[0][len("start /w quake2.exe"):]
    assert q2_start(line, cfg, OLD_AUTOEXEC, fr) == [("gl", "3dfxgl", "3")] * 2
    assert q2_start(line, cfg, NEW_AUTOEXEC, fr) == [("gl", "3dfxgl", "3")]


@pytest.mark.parametrize("cfg", SAVED)
@pytest.mark.parametrize("bat,want", [(w9.Q2W9X_VOODOO_BAT, ("gl", "3dfxgl", "3")),
                                      (w9.Q2W9X_SOFT_BAT, ("soft", None, "3"))])
def test_the_win9x_launchers_load_their_renderer_once(bat, want, cfg):
    starts = [l for l in bat.replace("\r\n", "\n").split("\n") if l.startswith("start /w quake2.exe")]
    assert len(starts) == 1
    loads = q2_start(starts[0][len("start /w quake2.exe"):], cfg, NEW_AUTOEXEC,
                     _fleetres_of(bat, "baseq2"))
    assert loads == [want]


def _round_lines(octet):
    """The Quake II lines lanparty.py would run on one box in a whole-fleet round."""
    t = lp.load_titles()["Quake2"]
    text = lp.render_bat(lp.bat_for(t, octet), octet, lp.host_ip_of(t)).decode("ascii")
    return text, [l for l in text.split("\r\n") if re.match(r'start (""|/w) quake2\.exe', l)]


@pytest.mark.parametrize("cfg", SAVED)
@pytest.mark.parametrize("octet", [124, 240, 243])
def test_the_lan_round_launchers_load_their_renderer_once(octet, cfg):
    """scripts/fleet/lanparty_titles.json's Quake2 rows. The XP row named vid_ref and no driver,
    and the Win98 row named nothing - fleetres.cfg alone set it, too late to choose the driver."""
    text, starts = _round_lines(octet)
    assert len(starts) == 1
    line = re.sub(r'^start (""|/w) quake2\.exe', "", starts[0]).replace("%FR_Q2WIDE%", "9")
    fr = _fleetres_of(text, "baseq2").replace("%FR_Q2WIDE%", "9")
    want = ("gl", "3dfxgl", "3") if octet == 243 else ("gl", "opengl32", "9")
    assert q2_start(line, cfg, NEW_AUTOEXEC, fr) == [want]
    assert "+connect 192.168.1.132:27910" in starts[0]
    if octet == 243:
        assert 'set name "Fleet243"' in fr, "the name moved into fleetres.cfg to fit the line"
        assert max(len(l) for l in text.split("\r\n")) <= 126, "COMMAND.COM's line limit"


@pytest.mark.parametrize("cfg", SAVED)
def test_the_lan_party_join_loads_opengl32_once(cfg):
    bat = lp.GAMES["q2"]["bat"]
    run = [l for l in bat.split("\r\n") if l.startswith('start "" quake2.exe')]
    assert len(run) == 1
    line = run[0][len('start "" quake2.exe'):].replace("%FR_Q2WIDE%", "9").replace("{name}", "player")
    assert q2_start(line, cfg, NEW_AUTOEXEC, _xp_fleetres("baseq2", "9")) == [("gl", "opengl32", "9")]


# --- the share --------------------------------------------------------------------------------

Q2_AUTOEXECS = ["Quake2Complete/baseq2/autoexec.cfg", "Quake2Complete/xatrix/autoexec.cfg",
                "Quake2Complete/rogue/autoexec.cfg", "Quake2Complete/ctf/autoexec.cfg",
                "Quake2Win9x/baseq2/autoexec.cfg"]


def test_the_recipes_cover_every_quake2_autoexec():
    covered = {"%s/%s" % (t, rel) for t, spec in sf.TITLES.items()
               for rel in spec.get("cfg_q2renderer", [])}
    assert covered == set(Q2_AUTOEXECS)


@_share
@pytest.mark.parametrize("rel", Q2_AUTOEXECS)
def test_the_share_sets_no_renderer_in_autoexec(rel):
    text = open(os.path.join(LIB, rel), "rb").read().decode("latin-1")
    assert sf.q2_renderer_autoexec(text) == text.replace("\r\n", "\n"), \
        "%s still sets the renderer - run stage-fleetres.py --only %s" % (rel, rel.split("/")[0])
    assert len(text.encode("latin-1")) < 7000, "Quake II's command buffer is 8 KB"


@_share
@pytest.mark.parametrize("moddir,gameset", XP)
def test_the_share_xp_launchers_carry_the_renderer(moddir, gameset):
    names = {"baseq2": "Quake II.bat", "xatrix": "Quake II - The Reckoning.bat",
             "rogue": "Quake II - Ground Zero.bat", "ctf": "Quake II - ThreeWave CTF.bat"}
    text = open(os.path.join(LIB, "Quake2Complete", names[moddir]), "rb").read().decode("latin-1")
    starts = [l for l in text.replace("\r\n", "\n").split("\n") if l.startswith('start "" quake2.exe')]
    assert starts == [sf._q2gl_start(gameset)]
    auto = open(os.path.join(LIB, "Quake2Complete", moddir, "autoexec.cfg"), "rb").read().decode("latin-1")
    for cfg in SAVED:
        assert q2_start(starts[0][len('start "" quake2.exe'):].replace("%FR_Q2WIDE%", "9"), cfg,
                        auto, _xp_fleetres(moddir, "9")) == [("gl", "opengl32", "9")]
