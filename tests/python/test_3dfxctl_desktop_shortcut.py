"""The 3dfx Control Panel's desktop shortcut survives GAMESYNC (agent 1.93.3).

push_3dfxctl.py puts a "3dfx Control Panel" shortcut on the All Users desktop,
and every GAMESYNC ends by sweeping each desktop .lnk it did not write or claim
itself - so on .124 the shortcut was gone after two quiet syncs (2026-09-29).
The agent now places and claims it exactly like "Retro Agent"/"Retro Chat",
through gs_tool_shortcut(), which does nothing when the exe is absent - so a box
the panel was never pushed to gets no icon.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GS = (REPO / "agent" / "src" / "gamesync.c").read_text(encoding="latin-1")
PUSH = (REPO / "scripts" / "3dfx" / "3dfxctl" / "push_3dfxctl.py").read_text()


def _body(name):
    i = GS.index("\nvoid " + name + "(")
    return GS[i:GS.index("\n}\n", i)]


def test_the_agent_places_and_claims_the_panel_shortcut():
    body = _body("gs_place_tool_shortcuts")
    # First agent release after 1.101.0: the path is no longer a literal. It is
    # resolved beside the running agent first and falls back to C:\RETRO_AGENT
    # (toolpath.h), because .186 ran the stack from D:\RETRO_AGENT and the
    # literal gave that box no Retro Chat icon at all. The icon must come from
    # the SAME directory as the exe that won, or the pair could be split
    # across two drives.
    assert re.search(r'gs_tool_shortcut\(gs_tool_leaf\("3dfxctl\.exe", fxexe, sizeof\(fxexe\)\),\s*'
                     r'"3dfx Control Panel",\s*'
                     r'gs_tool_sibling\(fxexe, "fxpanel\.ico", fxico, sizeof\(fxico\)\)\);', body)


def test_the_panel_path_is_not_hard_coded_again():
    r"""The regression this replaced: a literal C:\RETRO_AGENT target."""
    body = _body("gs_place_tool_shortcuts")
    assert "C:\\\\RETRO_AGENT" not in body, (
        "gs_place_tool_shortcuts() names a fixed C:\\RETRO_AGENT path again - "
        "a box installed on another volume (D: on .186) silently gets no icon, "
        "because gs_tool_shortcut() treats a missing exe as 'not installed here'. "
        "Resolve it with gs_tool_leaf() instead."
    )
    assert "TP_FIXED_DIR" in GS, "the C:\\RETRO_AGENT fallback must still exist"


def test_the_chat_shortcut_is_resolved_beside_the_agent():
    """The case that motivated toolpath.h: the Retro Chat icon. The negative
    test above passes just as well if the line is deleted outright, so pin the
    line itself - resolved with gs_tool_leaf(), like the panel."""
    body = _body("gs_place_tool_shortcuts")
    assert re.search(r'gs_tool_shortcut\(gs_tool_leaf\("retro_chat\.exe", chat, sizeof\(chat\)\),\s*'
                     r'"Retro Chat",\s*NULL\);', body), (
        "gs_place_tool_shortcuts() no longer places the Retro Chat shortcut "
        "through gs_tool_leaf() - a box whose agent is not in C:\\RETRO_AGENT "
        "loses its chat icon again, silently.")


def test_same_name_and_path_as_the_push_tool():
    # a different name would leave two icons; a different path would never match
    assert re.search(r'LNK_NAME = "3dfx Control Panel"', PUSH)
    assert 'BOXDIR = r"C:\\RETRO_AGENT"' in PUSH and 'TARGET = BOXDIR + r"\\3dfxctl.exe"' in PUSH


def test_absent_exe_means_no_shortcut():
    i = GS.index("static void gs_tool_shortcut(")
    body = GS[i:GS.index("\n}\n", i)]
    assert body.index("if (!gs_file_exists(exe))") < body.index("gs_make_shortcut(")


def test_an_existing_shortcut_must_also_name_the_logo():
    i = GS.index("static void gs_tool_shortcut(")
    body = GS[i:GS.index("\n}\n", i)]
    assert "gs_lnk_points_at(lnk, exe) && (!icon || gs_lnk_has_icon(lnk, icon))" in body
    assert "gs_make_shortcut(exe, workdir, lnk, name, icon)" in body


def test_the_panel_is_copied_before_the_shortcuts_on_a_managed_box_only():
    i = GS.index("DWORD WINAPI gamesync_thread(")
    body = GS[i:GS.index("\n}\n", i)]
    guard = body.index("if (!host_manages_this_box())")
    ensure = body.index("fxpanel_ensure();")
    place = body.index("gs_place_tool_shortcuts();", ensure)
    assert guard < ensure < place


def test_the_agent_deploys_the_files_the_push_tool_publishes():
    src = (REPO / "agent" / "src" / "fxpanel.c").read_text()
    assert '{ "3dfxctl.exe", "fxpanel.ico" }' in src
    assert 'RA_SHARE_DIR "\\\\3dfx"' in src
    assert 'ICO_NAME = "fxpanel.ico"' in PUSH
    assert 'ICO = HERE / "fxpanel.ico"' in PUSH


# --- the icon is OURS (user decision 2027-01-02), and every Windows draws it ---

CTL = REPO / "scripts" / "3dfx" / "3dfxctl"


def test_the_agent_no_longer_deploys_3dfxs_logo():
    """3dfxlogo.ico was 3dfx's trademark logo. The agent must not copy it or
    point a shortcut at it again; the only mention left in fxpanel.c is the
    retired name it deletes - and only once OUR icon is in place."""
    src = (REPO / "agent" / "src" / "fxpanel.c").read_text()
    assert '#define FXP_RETIRED_ICON "3dfxlogo.ico"' in src
    assert src.count('"3dfxlogo.ico"') == 1, "3dfxlogo.ico is named somewhere besides the retired-file define"
    assert '"3dfxlogo.ico"' not in GS, "gamesync.c points a shortcut at 3dfxlogo.ico again"
    i = src.index("the retired 3dfx-logo icon")
    block = src[i:src.index("char rec[700]", i)]
    assert block.index("fxp_stat(ico,") < block.index("DeleteFileA(old)"), (
        "the old icon is deleted before ours is checked to be in place")
    assert not (CTL / "3dfx_logo_src.ico").exists(), "3dfx's logo is back in the repository"
    assert "3dfx_logo_src" not in (CTL / "make_icon.py").read_text().split('"""', 2)[2], (
        "make_icon.py reads the 3dfx logo again - the icon must be drawn by code")


def _ico_entries(data):
    import struct
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1) and count > 0
    out = []
    for i in range(count):
        w, h, _c, _r, _p, _b, size, off = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert off + size <= len(data), "truncated icon image"
        blob = data[off:off + size]
        assert blob[:4] != b"\x89PNG", "a PNG-compressed entry - nothing before Vista decodes it"
        hsize, bw, bh, planes, bpp = struct.unpack_from("<IiiHH", blob, 0)
        assert hsize == 40 and bw == (w or 256) and bh == 2 * (h or 256) and planes == 1
        out.append((bw, bpp))
    return out


def test_the_icon_is_bmp_images_that_xp_and_9x_both_draw():
    """Windows 9x draws BMP icon images of 24 bits or fewer only, XP decodes no
    PNG entry (scripts/validate-staged-library.py icon_9x_problem /
    icon_xp_problem): fxpanel.ico is 16/32/48 px at 8 and 24 bits, nothing else."""
    data = (CTL / "fxpanel.ico").read_bytes()
    ents = _ico_entries(data)
    assert all(bpp <= 24 for _, bpp in ents), ents
    assert sorted(ents) == sorted((n, b) for n in (16, 32, 48) for b in (8, 24)), ents
    # the exe's own icon resource (3dfxctl.rc) is the same picture
    assert (CTL / "3dfxctl.ico").read_bytes() == data


def test_the_icon_is_what_the_generator_draws():
    """fxpanel.ico is make_icon.py's output, byte for byte - a hand-edited or
    re-extracted file would pass the format check above."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("fx_make_icon", CTL / "make_icon.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ico, _ = mod.build()
    assert ico == (CTL / "fxpanel.ico").read_bytes(), "run python3 scripts/3dfx/3dfxctl/make_icon.py"


def test_the_library_validator_accepts_the_icon():
    import importlib.util
    spec = importlib.util.spec_from_file_location("vsl", REPO / "scripts" / "validate-staged-library.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    path = str(CTL / "fxpanel.ico")
    assert mod.icon_xp_problem(path) is None
    assert mod.icon_9x_problem(path) is None
