"""retro_chat 0.18.0 (2026-12-15): Claude Code-style slash commands, Esc to
interrupt, Tab completion, and the fleet theme's phosphor green. Source checks:
the client is a Win32 console exe that only runs on the fleet."""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "agent" / "tools" / "retro_chat.c").read_text()
THEME = (Path(__file__).resolve().parents[2] / "scripts" / "retro-wallpaper"
         / "retro_theme.reg").read_text()


def test_every_text_colour_is_a_theme_green():
    colours = dict(re.findall(r"#define (COLOR_\w+)\s+(\w+)", SRC))
    assert colours, "colour defines not found"
    assert set(colours.values()) <= {"GREEN_BRIGHT", "GREEN_DIM"}, colours
    assert "#define GREEN_BRIGHT    (FOREGROUND_GREEN | FOREGROUND_INTENSITY)" in SRC
    # the theme's TitleText/HilightText is the bright green the console pins
    assert '"TitleText"="0 255 0"' in THEME and "RGB(0, 255, 0)" in SRC


def test_palette_pin_is_resolved_at_run_time_never_imported():
    # a static import of a Vista+ console call stops the exe loading on 9x/XP
    assert 'GetProcAddress(k, "SetConsoleScreenBufferInfoEx")' in SRC
    assert re.search(r"\bSetConsoleScreenBufferInfoEx\s*\(", SRC) is None


def test_slash_commands_known_and_remote_ones_pass_through():
    cmds = re.search(r"SLASH_CMDS\[\] = \{(.*?)\};", SRC, re.S).group(1)
    for c in ("btw", "stop", "new", "help", "clear", "model", "status", "quit", "exit"):
        assert f'"{c}"' in cmds, c
    for remote in ('"/btw"', '"/stop"', '"/new"'):
        assert remote in SRC, f"{remote} must be sent to the brain as typed"


def test_esc_interrupts_and_tab_completes():
    assert "vk == VK_ESCAPE" in SRC and 'push_prompt(&s, "/stop")' in SRC
    assert "vk == VK_TAB" in SRC and "slash_complete();" in SRC


def test_shared_memory_commands_go_to_the_brain():
    """0.18.2: /remember /recall /forget are REMOTE commands - the brain keeps
    the shared memory - so they must be known (Tab completes them, they are not
    refused as unknown) and left out of the local :name rewrite."""
    cmds = re.search(r"SLASH_CMDS\[\] = \{(.*?)\};", SRC, re.S).group(1)
    for c in ("remember", "recall", "forget"):
        assert f'"{c}"' in cmds, c
        assert f'_strnicmp(g_input_buf, "/{c}", {len(c) + 1}) != 0' in SRC, \
            f"/{c} must be sent to the brain as typed, not rewritten to :{c}"
        assert f"/{c}" in SRC.split("static void print_help(void)", 1)[1].split("}", 1)[0], \
            f"/help must list /{c}"
