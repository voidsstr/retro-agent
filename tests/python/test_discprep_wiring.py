"""DISCPREP (agent 1.106.0) is wired in, and its safety guards stay in place.

The decisions are tested true-source in tests/native/test_discprep.c; this
pins the parts that live in Win32 code and would fail silently on a box:
the startup thread must exist, must wait for GAMESYNC (an image GAMESYNC is
still copying must never be mounted half-written), and must never manage a
modern Windows host.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = (ROOT / "agent/src/discprep.c").read_text()


def test_the_startup_thread_is_spawned():
    main = (ROOT / "agent/src/main.c").read_text()
    assert re.search(r"spawn_helper\(discprep_thread,", main)
    assert "src/discprep.c" in (ROOT / "agent/Makefile").read_text().replace("$(SRCDIR)", "src")


def test_the_command_is_registered_and_report_mode_is_allowed_everywhere():
    row = re.search(r'\{\s*"DISCPREP",\s*1,\s*NULL,\s*handle_discprep,\s*(\d)\s*\}',
                    (ROOT / "agent/src/handlers.c").read_text())
    assert row, "DISCPREP row missing"
    # 0 = allowed on a modern host; `apply` checks host_manages_this_box itself
    assert row.group(1) == "0"


def test_it_waits_for_gamesync_before_mounting():
    thread = SRC[SRC.index("DWORD WINAPI discprep_thread"):]
    thread = thread[:thread.index("\n}\n")]
    assert "gamesync_busy()" in thread
    assert thread.index("gamesync_busy()") < thread.index("dp_run_pass(1")


def test_mounting_and_installing_respect_the_host_policy():
    assert "host_manages_this_box()" in SRC[SRC.index("static void dp_run_pass"):]
    assert "host_manages_this_box()" in SRC[SRC.index("static void dp_install"):]


def test_a_mount_is_confirmed_by_the_drive_not_by_the_exit_code():
    mount = SRC[SRC.index("static void dp_mount_all"):]
    mount = mount[:mount.index("\n}\n")]
    assert "dp_title_present(labels, t)" in mount
    assert "MOUNT FAILED" in mount


def test_the_trust_step_comes_before_the_installer():
    inst = SRC[SRC.index("static void dp_install"):]
    assert inst.index("TrustedPublisher") < inst.index("/UNATTENDED")
