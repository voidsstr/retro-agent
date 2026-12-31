"""The fleet folder moved to Files\\Utility\\Retro Automation (agent 1.107.0)."""
import importlib.util
import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "share_move_status", REPO / "scripts/fleet/share-move-status.py")
sms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sms)


def test_only_a_record_from_a_moved_agent_counts(tmp_path):
    for host, ver in (("A", "1.107.0"), ("B", "1.106.2"), ("C", "1.110.3"), ("D", "1.99.9")):
        (tmp_path / (host + ".json")).write_text(json.dumps({"agent_version": ver}))
    (tmp_path / "E.json").write_text("{half a rec")
    moved, waiting = sms.survey(str(tmp_path))
    assert [r[0] for r in moved] == ["A", "C"]
    assert [r[0] for r in waiting] == ["B", "D", "E"]


def test_no_live_code_names_the_old_folder():
    """One leftover path is a box or a script reading a frozen stub, silently."""
    out = subprocess.run(["git", "ls-files", "agent", "scripts", "provisioning"],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout
    allowed = {"agent/shared/sharepath.h", "scripts/fleet/share-move-status.py",
               "scripts/3dfx/3dfxctl/DEPLOY.md", "provisioning/dali/README.md",
               "scripts/dosgames/stage_dali_lan.py"}
    old = re.compile(r"(?<!Files\\)(?<!Files\\\\)(?<!Files/)Utility(?:\\{1,2}|/)Retro(?: |%20)Automation")
    bad = []
    for name in out.splitlines():
        p = REPO / name
        if name in allowed or p.suffix not in (".c", ".h", ".py", ".sh", ".bat", ".BAT",
                                               ".json", ".md", "") or not p.is_file():
            continue
        if old.search(p.read_text(encoding="latin-1")):
            bad.append(name)
    assert bad == []


def test_stored_paths_are_migrated_before_any_helper_reads_them():
    src = (REPO / "agent/src/main.c").read_text(encoding="latin-1")
    assert 0 < src.index("    sharepath_migrate();") < src.index("spawn_helper(clockfix_thread")
