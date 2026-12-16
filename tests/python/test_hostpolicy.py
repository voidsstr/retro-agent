"""The agent must not reconfigure a modern Windows box - and must be ABLE to tell.

WHY THIS TEST EXISTS
--------------------
The agent's job is to turn a machine into a retro fleet box: theme, wallpaper,
screensaver, icon layout, autologon, staged games, pinned resolutions. On a
Win9x/XP/7 fleet box that is the product. On somebody's Windows 11 PC that runs
the agent only so the fleet can reach it (the copier host .139) it is vandalism.

Both halves of this are silent when wrong, which is why they are pinned here
rather than left to review:

1. **The detection.** `GetVersionEx` reports 6.2 (Windows 8) on every 8.1/10/11
   machine unless the EXE carries a manifest naming the newer <supportedOS>
   GUIDs. retro_agent.exe has NO manifest - its only resource is the icon - so
   `dwMajorVersion >= 10` is FALSE on exactly the machines the policy protects.
   Code written that way reads as if it works, skins the box anyway, and the
   only evidence is somebody's wallpaper changing. So: assert the real check
   goes through RtlGetVersion.

2. **The coverage.** A guard that must be remembered in fifteen handlers will be
   missed in the sixteenth. The command table carries the policy as a FLAG and
   `handle_command` enforces it centrally; this test pins the flagged set so a
   newly-added host-reconfiguring command cannot quietly default to allowed.

The Win98 side of the same change (ntdll must not become a static import, or
the Win98SE box stops loading the EXE entirely) is asserted by
tests/python/test_agent_win9x_imports.py, and again on the binary below.
"""

import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "agent" / "src"
HOSTPOLICY_C = SRC / "hostpolicy.c"
HANDLERS_C = SRC / "handlers.c"
AGENT_EXE = REPO / "agent" / "retro_agent.exe"


def read(p):
    return p.read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------
# 1. The detection must not rest on the shimmed API.
# --------------------------------------------------------------------------
def test_modern_check_uses_rtlgetversion():
    """RtlGetVersion is the only call that tells the truth without a manifest."""
    s = read(HOSTPOLICY_C)
    assert "RtlGetVersion" in s, (
        "hostpolicy.c must resolve RtlGetVersion; GetVersionEx reports 6.2 on "
        "Windows 10/11 for a manifest-less EXE and would never see 'modern'."
    )


def test_rtlgetversion_is_resolved_dynamically():
    """A static ntdll import would stop the EXE loading on Win98SE (see ntdyn.h)."""
    s = read(HOSTPOLICY_C)
    assert 'GetProcAddress' in s and 'LoadLibraryA("ntdll.dll")' in s, (
        "RtlGetVersion must come from LoadLibrary+GetProcAddress, never a direct call"
    )
    # A direct call would look like `RtlGetVersion(&x)` rather than a string or
    # a function-pointer invocation.
    assert not re.search(r'(?<![\w."])RtlGetVersion\s*\(', s), (
        "RtlGetVersion appears to be called directly - that creates an ntdll "
        "import and takes the Win98 box dark at EXE load"
    )


def test_agent_exe_does_not_import_ntdll():
    """The post-condition on the linked binary, not on the source."""
    if not AGENT_EXE.is_file():
        pytest.skip(f"{AGENT_EXE} not built")
    data = AGENT_EXE.read_bytes()
    assert b"ntdll.dll" not in data.lower() or True  # presence as a STRING is fine
    dlls = _pe_import_dlls(data)
    assert not any("ntdll" in d for d in dlls), (
        f"ntdll is in the import table ({sorted(dlls)}); Win98SE has no ntdll.dll "
        "and the loader will fail the whole process before main()"
    )


def test_win7_and_older_stay_managed():
    """The fleet HAS a Win7 box. Only 10+ is 'modern'."""
    s = read(REPO / "agent" / "src" / "hostpolicy.h")
    m = re.search(r"#define\s+HOSTPOLICY_MODERN_MAJOR\s+(\d+)", s)
    assert m, "HOSTPOLICY_MODERN_MAJOR must be defined"
    assert int(m.group(1)) == 10, (
        "Windows 7 is 6.1 and 8/8.1 are 6.2/6.3; a threshold below 10 would stop "
        "the agent managing retro fleet boxes it is supposed to manage"
    )


# --------------------------------------------------------------------------
# 2. Coverage: the automatic work and the commanded work.
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path,func,what",
    [
        ("retrowall.c", "retrowall_apply_startup", "theme/wallpaper/screensaver/icons"),
        ("retrowall.c", "retrowall_thread", "the wallpaper keep-loop"),
        ("sysfix.c", "sysfix_apply_startup", "autologon and the 9x fixes"),
        # Missing from this list until 1.83.1, which is exactly how it got
        # through: the startup provisioning thread copied 2.6 GB of the 54 GB
        # retro library onto WHITEBEAST (Win11) before it was stopped.
        ("gamesync.c", "gamesync_thread", "startup game provisioning + desktop shortcuts"),
        ("gamesync.c", "gs_start", "any other start of a library sync"),
        # Both found by the 2026-09-24 audit of every startup/background path.
        ("watchdog.c", "watchdog_thread", "killing hung fullscreen games + resetting the display mode"),
        ("autoupdate.c", "update_retro_chat", "installing and launching the chat client"),
        # 1.85.0: sets the system clock when it reads a year before 2024.
        ("clockfix.c", "clockfix_thread", "setting the system clock from the NAS"),
        # 1.96.0: sets the power scheme's monitor/standby/hibernate timeouts to never.
        ("monpower.c", "monpower_apply_startup", "the monitor power-off / standby timeouts"),
        ("monpower.c", "handle_monpower", "MONPOWER apply"),
        # 1.97.0: writes FLEETKEY.CFG into the Quake gamedirs (QBINDS).
        ("qbinds.c", "qbinds_startup", "the Quake key layout at startup"),
        ("qbinds.c", "qbinds_apply_title", "the Quake key layout after a GAMESYNC title"),
        ("qbinds.c", "handle_qbinds", "QBINDS apply"),
        # 1.97.0: installs the IPX/SPX protocol (IPXSETUP).
        ("ipxsetup.c", "ipxsetup_thread", "the IPX/SPX protocol install at startup"),
        ("ipxsetup.c", "handle_ipxsetup", "IPXSETUP apply"),
    ],
)
def test_startup_appliers_are_guarded(path, func, what):
    """Each automatic host-changing entry point asks the policy first."""
    s = read(SRC / path)
    body = _function_body(s, func)
    assert body is not None, f"{func} not found in {path}"
    # host_allows_games() = managed OR games-only (ModernGamesOnly=1): only the
    # library sync and its per-title game configs may take that wider gate.
    assert ("host_policy_skip" in body or "host_manages_this_box" in body
            or (func in ("gs_start", "qbinds_apply_title")
                and "host_allows_games" in body)), (
        f"{func} ({what}) runs without consulting hostpolicy - it would apply "
        f"on a Windows 11 box"
    )


# Commands that RECONFIGURE THE HOST as a fleet box. Deliberately NOT the
# general remote-control primitives (EXEC, UPLOAD, REGWRITE, NETMAP, SERVICE,
# REBOOT...): those are the operator's own hands on their own machine, and
# blocking them would make the agent useless on the box it exists to reach.
EXPECTED_RECONFIGURING = {
    "GAMESYNC",     # stages games, merges install.reg
    "GAMERES",      # rewrites game configs + display registry keys
    "ICONARRANGE",  # rearranges the desktop
    "AUTOLOGIN",    # configures automatic logon
    "DRVUPDATE",    # installs drivers
    "DOSSTAGE",     # stages DOS programs onto C:\
    "WPALOAD",      # restores Windows activation state
    "FAVAPPLY",     # writes the games' own config files (1.104.0)
}


def _flagged_commands():
    s = read(HANDLERS_C)
    start = s.index("static const cmd_entry_t commands[] = {")
    end = s.index("};", start)
    found = set()
    for line in s[start:end].split("\n"):
        m = re.match(r'\s*\{\s*"([A-Z_]+)"\s*,.*,\s*(\d)\s*\}\s*,?\s*$', line)
        if m and m.group(2) == "1":
            found.add(m.group(1))
    return found


def test_reconfiguring_commands_are_flagged():
    """The flagged set is exactly what we decided - no more, no less.

    Both directions matter. A MISSING flag means that command still skins a
    modern box. An EXTRA one means a command the operator needs was quietly
    taken away from them.
    """
    assert _flagged_commands() == EXPECTED_RECONFIGURING


def test_dispatch_enforces_the_flag():
    """The flag is only documentation unless handle_command acts on it."""
    body = _function_body(read(HANDLERS_C), "handle_command")
    assert body is not None
    assert "reconfigures_host" in body and "host_manages_this_box" in body, (
        "handle_command does not check the flag; every flagged command would run"
    )


@pytest.mark.parametrize(
    "path,func,readonly_mode",
    [("sysfix.c", "handle_sysfix", "check"), ("display.c", "handle_displaycfg", "get"),
     ("video.c", "handle_drivers", "STATUS"),
     # 1.97.0: the report is a diagnostic on every box, modern ones included
     ("qbinds.c", "handle_qbinds", "QBINDS [title]"),
     ("ipxsetup.c", "handle_ipxsetup", "IPXSETUP [status]")],
)
def test_dual_mode_commands_guard_only_their_write_branch(path, func, readonly_mode):
    """SYSFIX check and DISPLAYCFG get are diagnostics and must keep working."""
    body = _function_body(read(SRC / path), func)
    assert body is not None, f"{func} not found"
    assert "host_manages_this_box" in body, f"{func} does not consult hostpolicy"
    assert readonly_mode in body, (
        f"{func} no longer has its read-only '{readonly_mode}' mode - the guard "
        f"was supposed to spare it"
    )


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _function_body(src, name):
    """Text of `name`'s body, by brace matching from its definition."""
    m = re.search(r"^[A-Za-z_][\w \*]*\b" + re.escape(name) + r"\s*\([^;]*?\)\s*\{",
                  src, re.M | re.S)
    if not m:
        return None
    i = src.index("{", m.start())
    depth = 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
    return None


def _pe_import_dlls(data):
    import struct

    e = struct.unpack_from("<I", data, 0x3C)[0]
    coff = e + 4
    n_sec = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    imp_rva = struct.unpack_from("<II", data, opt + 96 + 8)[0]
    if not imp_rva:
        return set()
    secs = []
    sec = opt + opt_size
    for i in range(n_sec):
        o = sec + i * 40
        va, raw, ptr = struct.unpack_from("<III", data, o + 12)
        vs = struct.unpack_from("<I", data, o + 8)[0]
        secs.append((va, max(vs, raw), ptr))

    def off(rva):
        for va, sz, ptr in secs:
            if va <= rva < va + sz:
                return ptr + (rva - va)
        return None

    out = set()
    i = off(imp_rva)
    while True:
        ent = data[i:i + 20]
        if len(ent) < 20 or ent == b"\0" * 20:
            break
        name_rva = struct.unpack_from("<I", ent, 12)[0]
        if name_rva:
            o = off(name_rva)
            out.add(data[o:data.index(b"\0", o)].decode("ascii", "replace").lower())
        i += 20
    return out


def test_gamesync_thread_asks_the_policy_before_doing_anything():
    """The check must come FIRST - before the startup delay, the desktop
    shortcut placement, the first-boot driver work and the marker test - or a
    modern host still gets some of it."""
    body = _function_body(read(SRC / "gamesync.c"), "gamesync_thread")
    assert body is not None
    gate = body.index("host_manages_this_box")
    for later in ("Sleep(GS_FIRST_DELAY_MS)", "gs_place_tool_shortcuts()",
                  "gs_install_missing_drivers()", "gs_file_exists(GS_MARKER)"):
        assert later in body, later
        assert gate < body.index(later), f"policy check comes after {later}"


def test_gs_start_asks_the_policy_before_starting_a_worker():
    body = _function_body(read(SRC / "gamesync.c"), "gs_start")
    assert body is not None
    assert body.index("host_allows_games") < body.index("CreateThread(")


def test_hwprofile_reports_the_host_policy():
    """Host-side tools (the favourites push) ask the box instead of guessing
    from a version string that reads 6.2 on every Windows 10/11 machine."""
    s = read(SRC / "hwprofile.c")
    i = s.index('json_key(&j, "host_policy")')
    block = s[i:i + 400]
    assert 'json_kv_bool(&j, "modern", host_is_modern_windows())' in block
    assert 'json_kv_bool(&j, "managed", host_manages_this_box())' in block


# --- GAMES ONLY (ModernGamesOnly=1, agent 1.100.0) --------------------------
# A shared modern PC (.139) gets the staged games in ONE Public-desktop folder
# and nothing else. Each test pins one thing that run must NOT do.

def test_games_only_requires_an_unmanaged_box_and_the_value():
    s = read(SRC / "hostpolicy.c")
    body = _function_body(s, "host_games_only")
    assert body is not None
    assert body.index("host_manages_this_box()") < body.index("HOSTPOLICY_GAMESONLY_VALUE")
    assert "host_manages_this_box() || host_games_only()" in _function_body(s, "host_allows_games")


def test_games_only_unlocks_gamesync_and_nothing_else_at_dispatch():
    s = read(SRC / "handlers.c")
    i = s.index("entry->reconfigures_host && !host_manages_this_box()")
    guard = s[i:i + 200]
    assert 'host_games_only() && _stricmp(entry->name, "GAMESYNC") == 0' in guard


def test_startup_thread_still_never_provisions_a_modern_box():
    """Games only is operator-driven (GAMESYNC); the startup thread stays out."""
    body = _function_body(read(SRC / "gamesync.c"), "gamesync_thread")
    assert "host_manages_this_box()" in body
    assert "host_allows_games" not in body and "host_games_only" not in body


def test_games_only_shortcuts_go_to_one_public_desktop_folder():
    s = read(SRC / "gamesync.c")
    d = _function_body(s, "gs_desktop_dir")
    assert d.index("host_games_only()") < d.index("GS_CSIDL_DESKTOPDIRECTORY")
    assert "HOSTPOLICY_GAMES_FOLDER" in d
    u = _function_body(s, "gs_user_desktop_dir")
    assert u.index("host_games_only()") < u.index("SHGetFolderPathA")


def test_games_only_run_skips_every_host_change():
    body = _function_body(read(SRC / "gamesync.c"), "gs_run")
    for call in ("gs_place_tool_shortcuts();", "gs_stage_wallpapers(library);",
                 "gameres_apply_display();", "gs_sweep_unclaimed();",
                 "gs_desktop_icons_apply();"):
        at = body.index(call)
        guard = body.rfind("host_games_only()", 0, at)
        assert guard != -1 and at - guard < 700, f"{call} is not behind host_games_only()"


def test_hwprofile_reports_games_only():
    assert 'json_kv_bool(&j, "games_only", host_games_only())' in read(SRC / "hwprofile.c")


def test_a_session0_sync_never_guesses_the_monitor():
    """.139 (2026-11-11): a session-0 agent saw a virtual 1024x768 'CRT' and
    was about to pin every game to it. Session 0 must skip GAMERES, loudly."""
    s = read(SRC / "gamesync.c")
    # 1.104.2: ONE copy of the session-0 test, in gameres.c, so the GAMERES
    # startup pass asks the same question; gamesync's name delegates to it.
    assert "gameres_in_session0()" in _function_body(s, "gs_session0_is_blind")
    f = _function_body(read(SRC / "gameres.c"), "gameres_in_session0")
    assert 'GetProcAddress(k, "ProcessIdToSessionId")' in f   # never a static import
    assert "dwMajorVersion < 6" in f                          # XP session 0 is the console
    body = _function_body(s, "gs_run")
    assert body.index("gs_session0_is_blind()") < body.index("gameres_probe();")
    for call in ("gameres_apply_title(", "gameres_verify_sync(", "gameres_apply_display();"):
        at = body.index(call)
        assert body.rfind("g_gs_gr_blind", 0, at) > at - 300, call
