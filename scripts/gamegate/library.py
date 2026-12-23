"""Reading the staged library: requires.json and the launch.txt shortcut list.

The library lives on the SMB share at
    /mnt/retro-share/Files/Games-Library/<Title>/
and directories whose name starts with `_` are the library's own support
folders (_desktop, _patches), never titles - GAMESYNC skips them and so must
anything that enumerates alongside it, or the gate starts reporting a verdict
for the wallpaper directory.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from . import rules

DEFAULT_LIBRARY = Path("/mnt/retro-share/Files/Games-Library")
GATE_SUBDIR = "_gamegate"

#: The agent reads launch.txt with a single 1023-byte read, so a line past that
#: never becomes a shortcut. Mirrored here so the linter reports the same limit
#: the agent enforces rather than a different one.
LAUNCH_TXT_READ = 1023


@dataclass
class Title:
    name: str
    path: Path
    requires_raw: dict | None = None     # None = no file at all
    requires_error: str = ""
    shortcuts: list = None               # launch.txt first columns

    @property
    def has_requirements_file(self) -> bool:
        return self.requires_raw is not None

    def requirements(self, shortcut: str = "") -> rules.Requirements:
        return rules.parse_requirements(self.requires_raw, self.name, shortcut)


def _read_launch_txt(path: Path) -> list:
    """Return the launch.txt targets (first tab-separated column).

    Only the first LAUNCH_TXT_READ bytes are considered, because that is all
    the agent reads - a shortcut declared past that byte silently does not
    exist on any box, and a linter that read the whole file would call it fine.
    """
    f = path / "launch.txt"
    if not f.is_file():
        return []
    try:
        data = f.read_bytes()[:LAUNCH_TXT_READ]
    except OSError:
        return []
    out = []
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        out.append(line.split("\t")[0].strip())
    return out


def load_title(path: Path) -> Title:
    t = Title(name=path.name, path=path, shortcuts=_read_launch_txt(path))
    rj = path / "requires.json"
    if rj.is_file():
        try:
            t.requires_raw = json.loads(rj.read_text(encoding="utf-8",
                                                     errors="replace"))
            if not isinstance(t.requires_raw, dict):
                t.requires_error = "requires.json is not a JSON object"
                t.requires_raw = {}
        except (OSError, ValueError) as exc:
            # A broken file is reported, NOT silently treated as absent: the
            # gate fails open either way, but "somebody wrote a bad one" and
            # "nobody wrote one" need different follow-up.
            t.requires_error = f"unreadable requires.json: {exc}"
            t.requires_raw = {}
    return t


def load_library(root=None) -> list:
    root = Path(root) if root else DEFAULT_LIBRARY
    if not root.is_dir():
        raise FileNotFoundError(f"staged library not mounted: {root}")
    titles = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or entry.name.startswith("_") \
                or entry.name.startswith("."):
            continue
        titles.append(load_title(entry))
    return titles


def gate_dir(root=None) -> Path:
    root = Path(root) if root else DEFAULT_LIBRARY
    return root / GATE_SUBDIR


def verdict_path(profile_hash: str, root=None) -> Path:
    return gate_dir(root) / f"{profile_hash}.txt"


def _libwrite():
    import importlib.util
    here = Path(__file__).resolve().parents[1] / "fleet" / "libwrite.py"
    spec = importlib.util.spec_from_file_location("libwrite", here)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_verdict_file(profile_hash: str, text: str, root=None) -> Path:
    """Write it atomically-ish: a truncated file would be read by the agent as
    a shorter list of decisions, and every missing line silently means 'deploy'
    - so replace rather than rewrite in place.

    ON THE SHARE it goes through scripts/fleet/libwrite.py, like every other
    library writer: /mnt/retro-share (the default root) is mounted READ-ONLY,
    so the old tmp + os.replace raised "Read-only file system" on every publish
    from a headless session (2026-10-01). libwrite puts the file with
    sharewrite, reads it back through /mnt, and on a failed put leaves the
    previous verdicts in place - the same never-truncated guarantee."""
    d = gate_dir(root)
    final = d / f"{profile_hash}.txt"
    data = text.encode("ascii", errors="replace")
    lw = _libwrite()
    if lw.share_rel(str(final)) is not None:
        lw.writer_for(str(Path(root) if root else DEFAULT_LIBRARY)).write_bytes(str(final), data)
        return final
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{profile_hash}.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, final)
    return final


def read_verdict_file(profile_hash: str, root=None):
    """Read a published file back as [(title, Decision), ...], or [] if absent.

    Exists so a NARROWED publish can merge rather than replace. Reading what is
    already there is the difference between "update one title" and "delete the
    other 37", and those looked identical from the outside until it happened.

    The trailing "[rule]"/"[llm]" that format_verdict_file appends is stripped
    back off into decided_by, so a merge round-trip does not accumulate
    "... [rule] [rule] [rule]" one publish at a time. An [llm] row takes the
    file's `# model=` label(s), so the merged file still names who answered.
    """
    from . import rules
    f = gate_dir(root) / f"{profile_hash}.txt"
    try:
        text = f.read_text(encoding="ascii", errors="replace")
    except OSError:
        return []

    header_model = ""
    for line in text.splitlines():
        if line.startswith("# model="):
            header_model = line[len("# model="):].strip()
            break

    out = []
    for name, (verdict, limiting, reason) in \
            rules.parse_verdict_file(text).items():
        by = ""
        r = (reason or "").rstrip()
        for tag in ("rule", "llm"):
            suffix = f"[{tag}]"
            if r.endswith(suffix):
                by = tag
                r = r[:-len(suffix)].rstrip()
                break
        d = rules.Decision(verdict=verdict,
                           limiting="" if limiting == "-" else limiting,
                           reason=r, decided_by=by,
                           model=header_model if by == "llm" else "")
        out.append((name, d))
    return sorted(out, key=lambda x: x[0])
