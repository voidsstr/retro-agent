"""The agent's per-title resolution rules must agree with the staged library.

WHY THIS EXISTS. `agent/shared/gameres.h` carries a second copy of a decision
that already had a home: `scripts/fleet/stage-fleetres.py` generates the launcher
line for each title, and FLEETRES.EXE applies it at launch. The agent's copy
exists because a launcher cannot undo what GAMESYNC writes *after* it ran - a
staged `install.reg` is merged at the end of every sync and Half-Life's re-pins
the shared GoldSrc mode key to 1024x768 on every box. But a second COPY of one
decision is fine only while something forces the two to stay equal; a second
DECISION is how a fleet ends up with two answers and no way to tell which one a
box used.

So every assertion here is of the form "the C table names the same file, the
same key and the same shape of value as the mechanism that was measured on
hardware". It deliberately does NOT re-derive what the right resolution is -
that is `tests/native/test_gameres.c`'s job, against the same header the agent
compiles.

It SKIPS LOUDLY when the share is not mounted, for the reason
tests/test_staged_library.py does: a silent skip lets the library rot unnoticed.
"""

import os
import re
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
HEADER = os.path.join(REPO, "agent", "shared", "gameres.h")
LIB = "/mnt/retro-share/Files/Games-Library"

OPS = ("GR_OP_INI", "GR_OP_SETLINE", "GR_OP_KV", "GR_OP_REG", "GR_OP_CFG",
       "GR_OP_VARIANT")


def _c_string(tok):
    """A C string literal (or NULL) as Python text."""
    tok = tok.strip()
    if tok == "NULL":
        return None
    assert tok.startswith('"') and tok.endswith('"'), tok
    return tok[1:-1].replace('\\\\', '\\').replace('\\"', '"')


def _split_args(body):
    """Split a rule initialiser on commas that are not inside a string."""
    out, cur, in_str, esc = [], "", False, False
    for ch in body:
        if esc:
            cur += ch
            esc = False
            continue
        if ch == "\\":
            cur += ch
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            cur += ch
            continue
        if ch == "," and not in_str:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    out.append(cur)
    return out


def load_rules():
    """Parse gr_rules[] out of the header the agent compiles.

    Parsed rather than reimplemented on purpose: a hand-kept Python copy of the
    table would be a THIRD place the answer lives, which is the problem this
    file exists to prevent one level up.
    """
    src = open(HEADER, encoding="utf-8").read()
    start = src.index("GR_DATA const gr_rule_t gr_rules[] = {")
    end = src.index("#define GR_RULE_COUNT", start)
    body = src[start:end]
    # Drop comments so a '{' or a quote inside one cannot be read as a rule.
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)

    rules = []
    for m in re.finditer(r"\{([^{}]*)\}", body):
        args = _split_args(m.group(1))
        if len(args) < 3:
            continue
        op = args[1].strip()
        assert op in OPS, "unknown op %r" % op
        rules.append({
            "title": _c_string(args[0]),
            "op": op,
            "file": _c_string(args[2]),
            "arg1": _c_string(args[3]) if len(args) > 3 else None,
            "arg2": _c_string(args[4]) if len(args) > 4 else None,
            "arg3": _c_string(args[5]) if len(args) > 5 else None,
        })
    return rules


RULES = load_rules()


def test_the_table_parsed_at_all():
    """A parser that silently reads zero rules would pass every test below."""
    assert len(RULES) > 40, "only %d rules parsed - the parser is broken, not " \
                            "the table" % len(RULES)
    assert len({r["title"] for r in RULES}) > 15


def test_no_rule_owns_a_launcher():
    """Two mechanisms owning one `.bat` has already destroyed a generated
    disc-mount launcher once (stage-fleetres.py's own DISCMOUNT_MARKERS comment
    records it). The agent must never write into a launcher: those belong to
    stage-fleetres.py."""
    for r in RULES:
        if r["op"] == "GR_OP_REG":
            continue
        assert not r["file"].lower().endswith(".bat"), r


def test_registry_rules_declare_root_and_type():
    """A typo in the root or the type prefix makes gr_w_reg() refuse the write,
    and the value is then simply never set - silently, which is the failure
    shape this whole area keeps producing."""
    for r in RULES:
        if r["op"] != "GR_OP_REG":
            continue
        assert r["file"] in ("HKLM", "HKCU"), r
        assert r["arg3"].startswith("dword:") or r["arg3"].startswith("sz:"), r


def test_goldsrc_rule_targets_the_key_install_reg_pins():
    """THE DEFECT THE PASS EXISTS FOR, asserted from both ends.

    HalfLife1/install.reg pins the shared GoldSrc mode key, gs_merge_reg()
    re-applies it on every sync, and there is no Software\\Valve\\CounterStrike
    key at all - so that one value is the mode for every GoldSrc title on the
    box. If the agent's rule ever names a different key, the pass runs, reports
    success and changes nothing."""
    goldsrc = [r for r in RULES
               if r["op"] == "GR_OP_REG"
               and r["arg1"] == "Software\\Valve\\Half-Life\\Settings"]
    assert goldsrc, "no rule covers the shared GoldSrc mode key"

    names = {r["arg2"] for r in goldsrc}
    # BOTH halves. The WON launcher's Screen* and the engine's EngineMode* are
    # two different sets and the engine comes up at its own 400x300 default
    # unless they agree - A/B'd on .133.
    for need in ("ScreenWidth", "ScreenHeight", "EngineModeW", "EngineModeH"):
        assert need in names, "the GoldSrc rule must set %s" % need

    for r in goldsrc:
        if r["arg2"] in ("ScreenWidth", "EngineModeW"):
            assert r["arg3"] == "dword:%W%", \
                "%s must take the panel's own width, not a constant" % r["arg2"]
        if r["arg2"] in ("ScreenHeight", "EngineModeH"):
            assert r["arg3"] == "dword:%H%", r


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted, so the rule table "
                           "was NOT checked against the staged library" % LIB)
def test_every_rule_names_a_real_title():
    """A rule for a title the library does not carry is dead code that reads
    like coverage."""
    have = {d.lower() for d in os.listdir(LIB)
            if os.path.isdir(os.path.join(LIB, d)) and not d.startswith("_")}
    for r in RULES:
        assert r["title"].lower() in have, \
            "%s is not a staged title" % r["title"]


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_file_rules_name_a_file_the_library_actually_ships():
    """A rule pointing at a path that does not exist writes nothing and says
    nothing, which is indistinguishable from working.

    GR_OP_CFG is exempt from the FILE half - fleetres.cfg is ours and is created
    - but its DIRECTORY must exist, or the agent would grow an empty `xatrix\\`
    on a box the mission pack never reached.
    """
    missing = []
    for r in RULES:
        if r["op"] == "GR_OP_REG":
            continue
        rel = r["file"].replace("\\", "/")
        target = os.path.join(LIB, r["title"], rel)
        if r["op"] == "GR_OP_CFG":
            target = os.path.dirname(target)
        if r["op"] == "GR_OP_VARIANT":
            # the ACTIVE name may legitimately be absent (a wide-only menu
            # file); the variants it is set from must be staged
            for src in (r["arg1"], r["arg2"]):
                if src and not os.path.exists(os.path.join(
                        LIB, r["title"], src.replace("\\", "/"))):
                    missing.append("%s: %s" % (r["title"], src))
            continue
        if not os.path.exists(target):
            missing.append("%s: %s" % (r["title"], r["file"]))
    assert not missing, "rules pointing at nothing:\n  " + "\n  ".join(missing)


def _live_fleetres(blob):
    """Does a launcher touch FLEETRES on a LIVE line - a call to FLEETRES.BAT,
    or writing fleetres.cfg itself (Quake2Win9x)? A mention in a `rem` is
    not a second writer: System Shock 2's mount launcher carries the
    template's comment about "the FLEETRES slot" and calls nothing, so the
    agent IS its only writer (and RainbowSix's, StarCraft's)."""
    for ln in blob.splitlines():
        s = ln.strip().lstrip("@").strip()
        low = s.lower()
        if not s or low.startswith("rem") or low.startswith("::"):
            continue
        if "fleetres" in low:
            return True
    return False


def test_live_fleetres_ignores_comments():
    assert not _live_fleetres("rem  And a JOIN launcher resolves ... the FLEETRES slot\r\n")
    assert not _live_fleetres(":: FLEETRES.BAT is not called here\r\n@rem fleetres\r\n")
    assert _live_fleetres('call "%~dp0FLEETRES.BAT" -cap 1280 960\r\n')
    assert _live_fleetres("echo set vid_ref \"soft\" >> baseq2\\fleetres.cfg\r\n")


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_agent_rules_agree_with_the_staged_launchers():
    """Where a title's launcher already sets the mode through FLEETRES, the
    agent's rule must name the SAME file. Two mechanisms writing two different
    files is how a box ends up with a resolution nobody can account for."""
    disagree = []
    for r in RULES:
        if r["op"] in ("GR_OP_REG", "GR_OP_VARIANT"):
            continue
        tdir = os.path.join(LIB, r["title"])
        bats = [f for f in os.listdir(tdir) if f.lower().endswith(".bat")]
        blob = ""
        for b in bats:
            try:
                blob += open(os.path.join(tdir, b), encoding="utf-8",
                             errors="replace").read()
            except OSError:
                pass
        if not _live_fleetres(blob):
            continue            # launcher-free title; the agent is the only writer
        base = os.path.basename(r["file"])
        if base.lower() not in blob.lower():
            disagree.append("%s: agent writes %s, no launcher mentions it"
                            % (r["title"], r["file"]))
    assert not disagree, "\n  ".join(disagree)


def test_the_kv_writer_is_handed_a_composed_line():
    """SOURCE ASSERTION for the one defect this pass shipped and then caught.

    `gr_w_line(..., kv=1)` replaces a whole LINE, so the GR_OP_KV branch must
    hand it "key=value". The first version handed it the bare value, which
    replaced `ResolutionX=1024` with `1024`; that no longer parses as key=value,
    so every later pass matched nothing and APPENDED another `1024`. Three runs
    on .191 left Descent 2's DESCENT.CFG with six junk lines and no resolution.

    tests/native/test_gameres.c pins gr_kv_line() itself. This pins that the
    caller USES it - which is the half that was actually wrong, and a test of
    the helper alone would have passed against the broken code.
    """
    src = open(os.path.join(REPO, "agent", "src", "gameres.c"),
               encoding="utf-8").read()
    branch = src[src.index("case GR_OP_KV"):]
    branch = branch[:branch.index("case GR_OP_CFG")]
    assert "gr_kv_line(" in branch, \
        "the GR_OP_KV branch must compose key=value with gr_kv_line()"
    assert "gr_w_line(path, a1, kvline, 1)" in branch, \
        "the composed line, not the bare value, is what gets written"


def test_a_launcher_gap_needs_a_launcher_that_does_call_fleetres():
    """SOURCE ASSERTION. VERIFY's summary.launcher_gaps counts titles where
    SOME launchers call FLEETRES and others do not. A config title whose
    launchers never touch FLEETRES (System Shock 2, Thief Gold: the cam.cfg
    rule is the whole mechanism) has the agent as its only writer - counting
    it would put two phantom findings on every box that has them. Measured
    before the change: 14 gaps on .110/.124/.186 under the old and new rule."""
    src = open(os.path.join(REPO, "agent", "src", "gameres.c"),
               encoding="utf-8").read()
    at = src.index("s->launcher_gaps++;")
    cond = src[src.rindex("if (", 0, at):at]
    assert cond.strip().startswith("if (lr.with && lr.without)"), cond
    assert "nrules" not in cond, cond


def test_an_append_never_glues_onto_an_unterminated_last_line():
    """SOURCE ASSERTION (gr_w_line is Win32 code the native suite cannot build).

    The copy loop writes a last line that has no newline without one, so an
    APPEND (the key absent - System Shock 2's and Thief Gold's staged cam.cfg
    carry no game_screen_size, agent 1.101.3) put the new line on the same
    line as the old last one: "master_volume 0game_screen_size 1024 768",
    neither setting read. Every staged cam.cfg ends in CRLF today, so the
    guard is for the file that does not - pinned here so it cannot go."""
    src = open(os.path.join(REPO, "agent", "src", "gameres.c"),
               encoding="utf-8").read()
    fn = src[src.index("static int gr_w_line("):]
    fn = fn[:fn.index("\n}\n")]
    app = fn[fn.index("if (!done) {"):]
    guard = app.index("if (sz > 0 && buf[sz - 1] != '\\n') fputs(\"\\r\\n\", o);")
    assert guard < app.index("fputs(line, o);"), \
        "an unterminated last line must be ended BEFORE the appended line"


def _cfg_bodies():
    """The GR_OP_CFG bodies out of gr_cfg_body(), as {kind: [setting lines]}."""
    src = open(HEADER, encoding="utf-8").read()
    fn = src[src.index("GR_FN const char *gr_cfg_body"):]
    fn = fn[:fn.index("\n}\n")]
    out, kind = {}, None
    for m in re.finditer(r'(?:if \(!strcmp\(kind, "([^"]+)"\)\)|return)\s*\n?|'
                         r'"((?:[^"\\]|\\.)*)"', fn):
        if m.group(1):
            kind = m.group(1)
        elif m.group(2) is not None:
            line = m.group(2).replace('\\"', '"').replace("\\n", "")
            if line and not line.startswith("//"):
                out.setdefault(kind, []).append(line)
    return out


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_a_shared_cfg_is_written_identically_by_both_writers():
    """A file BOTH the agent and the title's launcher write must get the same
    settings from each, or they rewrite one another forever.

    The launcher rebuilds `fleetres.cfg` from scratch at every start (`>` then
    `>>`); the agent writes it at every sync and rewrites it whenever one of
    its settings is missing. If the two disagree by one line - a refresh rate,
    say - every sync reports a change on a box where the game was launched, and
    the "0 value(s) changed" signal that catches real faults is gone.

    So: every setting line the agent writes must appear, with the SAME value,
    among the `echo` lines the launcher writes to the same file. The launcher
    may write MORE (SoF2's single-player launcher adds r_customaspect) - that
    is fine, the agent's containment check tolerates extras. The reverse is not.
    """
    bodies = _cfg_bodies()
    assert bodies, "gr_cfg_body() parsed to nothing - the parser is broken"

    # FR_* is the launcher's spelling of the agent's %TOKEN%. %HZ% was mapped
    # to %FR_HZ% here, which is a DIFFERENT number (the persisted desktop's
    # rate, the agent's %FRHZ%) - latent until a body used %HZ%. The per-target
    # rates have their own FR_ twins, computed by the same gr_target_hz()
    # (tests/python/test_fleetres_refresh_mirror.py).
    tok = {"%W%": "%FR_W%", "%H%": "%FR_H%", "%W43%": "%FR_W43%",
           "%H43%": "%FR_H43%", "%FOV%": "%FR_FOV%", "%Q2MODE%": "%FR_Q2MODE%",
           "%Q2WIDE%": "%FR_Q2WIDE%", "%HZQ2WIDE%": "%FR_HZQ2WIDE%",
           "%Q3MODE%": "%FR_Q3MODE%", "%FRHZ%": "%FR_HZ%", "%HZ%": "%FR_HZW%",
           "%HZW%": "%FR_HZW%", "%HZ43%": "%FR_HZ43%", "%HZQ2%": "%FR_HZQ2%",
           "%HZQ3%": "%FR_HZQ3%", "%SE1HZ%": "%FR_SE1HZ%"}

    problems = []
    for r in RULES:
        if r["op"] != "GR_OP_CFG":
            continue
        tdir = os.path.join(LIB, r["title"])
        echoes = ""
        for b in os.listdir(tdir):
            if b.lower().endswith(".bat"):
                echoes += open(os.path.join(tdir, b), encoding="utf-8",
                               errors="replace").read()
        base = os.path.basename(r["file"])
        if base not in echoes:
            continue                    # the launcher does not write this file
        for line in bodies.get(r["arg1"], []):
            want = line
            for a, b in tok.items():
                want = want.replace(a, b)
            if want not in echoes:
                problems.append("%s (%s): the agent writes %r but no launcher "
                                "echoes it — the two will rewrite each other "
                                "on every sync" % (r["title"], r["file"], want))
    assert not problems, "\n  " + "\n  ".join(problems)


def _turok_rules():
    return [r for r in RULES if r["title"] == "Turok2"]


def test_turok2_rules_use_the_launchers_ladder_not_sel43():
    """Turok 2 keeps one boolean per mode, and TWO writers set them: the
    launcher (stage-fleetres.py turok2_mode: T2SEL = 640, then 800 / 1024 as
    FR_W43 reaches them) and GAMERES. Until 2026-09-29 the rules used
    %SEL43:WxH% - "1" only when WxH IS the 4:3 target - and a 1080p box's 4:3
    target is 1280x960, which is not on Turok's list: GAMERES switched every
    mode OFF and the launcher switched 1024x768 ON, each undoing the other.
    The rows must carry %T2SEL:<w>% for exactly the launcher's ladder and a
    literal 0 for every other mode."""
    rows = _turok_rules()
    assert rows, "no Turok2 rules parsed"
    sel = {}
    for r in rows:
        assert "%SEL43:" not in (r["arg2"] or ""), \
            "%s still uses %%SEL43%% - see the docstring" % r["arg1"]
        m = re.search(r"%T2SEL:(\d+)%", r["arg2"] or "")
        if m:
            sel[int(m.group(1))] = r["arg1"]
    assert sorted(sel) == [640, 800, 1024], sel


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_turok2_ladder_matches_the_staged_launchers():
    """The same ladder, read from what is actually staged: every Turok 2
    launcher's `if "%T2SEL%"=="<w>"` values are the agent's T2SEL set."""
    want = {int(m.group(1)) for r in _turok_rules()
            for m in [re.search(r"%T2SEL:(\d+)%", r["arg2"] or "")] if m}
    tdir = os.path.join(LIB, "Turok2")
    seen = 0
    for b in os.listdir(tdir):
        if not b.lower().endswith(".bat") or b.lower() == "fleetres.bat":
            continue
        txt = open(os.path.join(tdir, b), encoding="utf-8",
                   errors="replace").read()
        got = {int(x) for x in re.findall(r'"%T2SEL%"=="(\d+)"', txt)}
        if got:
            seen += 1
            assert got == want, "%s: launcher ladder %s, agent %s" % (b, got, want)
    assert seen, "no staged Turok 2 launcher carries the T2SEL ladder"


def _incapable_titles():
    src = open(HEADER, encoding="utf-8").read()
    body = src[src.index("gr_incapable[] = {"):]
    body = body[:body.index("};")]
    return re.findall(r'\{\s*"([^"]+)"', body)


def test_incapable_titles_have_no_rules():
    """The incapable register only words VERIFY's answer for titles with
    NOTHING to write. A title that gains a rule has left it - delete its row,
    or VERIFY keeps calling a configurable title an engine limit."""
    inc = _incapable_titles()
    # a parse sanity floor, not a quota: System Shock 2 and Thief Gold left the
    # register on 2026-12-08 when their game_screen_size was measured (4 remain)
    assert len(inc) >= 4, "gr_incapable[] parsed to %r" % inc
    assert "StarCraft" in inc, "gr_incapable[] parsed to %r" % inc
    ruled = {r["title"].lower() for r in RULES}
    for t in inc:
        assert t.lower() not in ruled, "%s has rules AND is registered incapable" % t


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_incapable_titles_are_staged():
    have = {d.lower() for d in os.listdir(LIB)}
    for t in _incapable_titles():
        assert t.lower() in have, "%s is not a staged title" % t


def test_every_idtech2_cfg_title_has_its_exe_variant():
    """gl_mode 9 means 1920x1080 only on the PATCHED exe. Every title whose
    cfg rows write %Q2WIDE% must also have the GR_OP_VARIANT row that picks
    the exe by the same q2wide, or a 4:3 box keeps the 1080p menu (.123,
    2026-11-13) and a stock exe could be handed gl_mode 9 = 1600x1200."""
    cfg = {r["title"] for r in RULES
           if r["op"] == "GR_OP_CFG" and r["arg1"] == "idtech2"}
    exe = {r["title"] for r in RULES
           if r["op"] == "GR_OP_VARIANT" and r["file"].lower().endswith(".exe")}
    assert cfg and cfg == exe, (cfg, exe)


# --- UE1 GlideDrv's refresh: the launchers' UE1HZ and the agent's %GLIDEHZ% ---
# Both write [GlideDrv.GlideRenderDevice] RefreshRate into the same ini - the
# launchers at every start on a box whose 3dfx card drives the screen, the agent
# at every start and sync. The first agent version handed out the per-target
# best rate (t->hz) while the launchers hand out FR_HZ; on a box whose desktop
# is not at its best rate the two would rewrite each other forever (2026-12-05).

STAGER = os.path.join(REPO, "scripts", "fleet", "stage-fleetres.py")


def _header_glide_rates():
    src = open(HEADER, encoding="utf-8").read()
    fn = src[src.index("GR_FN int gr_glide_hz(int hz)"):]
    fn = fn[:fn.index("\n}")]
    m = re.search(r"rates\[\]\s*=\s*\{([^}]*)\}", fn)
    assert m, "gr_glide_hz has no rates[] table"
    return sorted(int(x) for x in m.group(1).split(","))


def test_glidedrv_rate_ladder_and_source_match_the_launchers():
    stager = open(STAGER, encoding="utf-8").read()
    m = re.search(r"^UE1_GLIDE_HZ\s*=\s*\(([^)]*)\)", stager, re.M)
    assert m, "stage-fleetres.py has no UE1_GLIDE_HZ"
    launcher = sorted(int(x) for x in m.group(1).split(",") if x.strip())
    assert _header_glide_rates() == launcher
    # the same SOURCE: FR_HZ is t->fr_hz (gr_fr_hz, one formula for both)
    src = open(HEADER, encoding="utf-8").read()
    tok = src[src.index('!strcmp(tok, "GLIDEHZ")'):]
    tok = tok[:tok.index(";")]
    assert "gr_glide_hz(t->fr_hz)" in tok, tok


@pytest.mark.skipif(not os.path.isdir(LIB),
                    reason="LOUD SKIP: %s is not mounted" % LIB)
def test_every_ini_a_launcher_gives_a_glide_rate_has_the_agent_row():
    """Read from what is STAGED: each launcher line that writes GlideDrv's
    RefreshRate names an ini; the agent must have a %GLIDEHZ% row for that
    title and file, and the launcher's ladder must be the header's table."""
    rows = {(r["title"].lower(), r["file"].lower()) for r in RULES
            if r["op"] == "GR_OP_INI" and r["arg1"] == "GlideDrv.GlideRenderDevice"
            and r["arg2"] == "RefreshRate" and r["arg3"] == "%GLIDEHZ%"}
    want = _header_glide_rates()
    missing, seen = [], 0
    for title in sorted(os.listdir(LIB)):
        tdir = os.path.join(LIB, title)
        if title.startswith("_") or not os.path.isdir(tdir):
            continue
        for b in os.listdir(tdir):
            if not b.lower().endswith(".bat"):
                continue
            txt = open(os.path.join(tdir, b), encoding="utf-8",
                       errors="replace").read()
            for m in re.finditer(r'-ini\s+"%~dp0([^"]+)"\s+GlideDrv\.GlideRenderDevice'
                                 r'\s+RefreshRate', txt, re.I):
                seen += 1
                if (title.lower(), m.group(1).lower()) not in rows:
                    missing.append("%s/%s writes %s" % (title, b, m.group(1)))
                ladder = sorted({int(x) for x in re.findall(
                    r"if %UE1HZN% GEQ (\d+) set UE1HZ=\1\b", txt)})
                assert ladder == want, "%s/%s ladder %s, header %s" % (
                    title, b, ladder, want)
    assert seen, "no staged launcher writes GlideDrv's RefreshRate"
    assert not missing, "\n  ".join(missing)
