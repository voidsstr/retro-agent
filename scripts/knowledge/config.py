"""Paths, configuration and small file helpers for the shared knowledge store.

Every path is resolved at CALL time, never at import, so a test (or a second
instance) can point the whole stack somewhere else with environment variables.
See DESIGN.md §3 (paths, configuration) and §12.1 (this module's contract).

Stdlib only: the brain imports this module, and the brain's venv carries no
numpy and no fastembed.
"""
from __future__ import annotations

import copy
import json
import os
import pwd
import stat
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

FLEET_USER_DEFAULT = "voidsstr"
PUBLIC_CONFIG = Path(__file__).resolve().parent / "sources.json"

# Lists under these dotted paths merge BY NAME when the override names an entry
# the public file already has (the override entry replaces it); every other
# list in the override replaces the public list outright.
NAMED_LISTS = {
    ("sources", "repos"),
    ("sources", "opnotes"),
    ("sources", "hostfiles"),
}

# Keys whose string values are paths (expanded by load_config). A key ending in
# one of _PATH_LIST_SUFFIXES holds a list of path strings.
_PATH_KEYS = {"path", "dir", "file", "root", "home"}
_PATH_SUFFIXES = ("_path", "_dir", "_file", "_root")
_PATH_LIST_SUFFIXES = ("_paths", "_dirs", "_files", "_globs")

_ACL_XATTRS = ("system.posix_acl_access", "system.posix_acl_default")


class ConfigError(Exception):
    """The configuration cannot be used (unreadable override, bad JSON)."""


class SchemaError(Exception):
    """A database carries a schema version this code does not know."""


# --------------------------------------------------------------------------- env

def _env(name: str) -> str | None:
    v = os.environ.get(name)
    return v if v else None


def fleet_user() -> str:
    return _env("RETRO_FLEET_USER") or FLEET_USER_DEFAULT


def fleet_uid() -> int:
    try:
        return pwd.getpwnam(fleet_user()).pw_uid
    except KeyError:
        return os.getuid()


def expand(p: str | os.PathLike) -> Path:
    """`~` and `$VARS` / `${VARS}` expanded."""
    return Path(os.path.expanduser(os.path.expandvars(str(p))))


# ------------------------------------------------------------------------- paths

def home() -> Path:
    v = _env("RETRO_KNOWLEDGE_HOME")
    return expand(v) if v else Path.home() / ".retro-fleet" / "knowledge"


def runtime_dir() -> Path:
    """`$XDG_RUNTIME_DIR/retro-knowledge` when XDG_RUNTIME_DIR belongs to the
    fleet user; otherwise (unset, or root's / a sudo shell's) the fleet user's
    `/run/user/<uid>/retro-knowledge` - the same rule the dashboard collector
    uses, so a root reader finds the service's files."""
    uid = fleet_uid()
    x = _env("XDG_RUNTIME_DIR")
    if x:
        try:
            if os.stat(x).st_uid == uid:
                return Path(x) / "retro-knowledge"
        except OSError:
            pass
    return Path(f"/run/user/{uid}") / "retro-knowledge"


def sock_path() -> Path:
    v = _env("RETRO_KNOWLEDGE_SOCK")
    return expand(v) if v else runtime_dir() / "knowledge.sock"


def status_path() -> Path:
    v = _env("RETRO_KNOWLEDGE_STATUS")
    return expand(v) if v else runtime_dir() / "status.json"


def chat_root() -> Path:
    v = _env("RETRO_CHAT_ROOT")
    return expand(v) if v else Path("/tmp/retro-chat")


def override_path() -> Path:
    v = _env("RETRO_KNOWLEDGE_CONFIG")
    return expand(v) if v else Path.home() / ".config" / "retro-knowledge" / "config.json"


def db_path(role: str, base: Path | None = None) -> Path:
    """role 'memory' | 'index'."""
    if role not in ("memory", "index"):
        raise ValueError(f"unknown database role {role!r}")
    return (base or home()) / f"{role}.db"


def spool_dir(base: Path | None = None) -> Path:
    return (base or home()) / "spool"


def primer_path(base: Path | None = None) -> Path:
    return (base or home()) / "primer.txt"


# ---------------------------------------------------------------------- config

def get(cfg: dict, dotted: str, default: Any = None) -> Any:
    """cfg value at 'a.b.c', or default when any step is missing."""
    cur: Any = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def _merge(base: Any, over: Any, path: tuple = ()) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = _merge(base[k], v, path + (k,)) if k in base else copy.deepcopy(v)
        return out
    if isinstance(base, list) and isinstance(over, list) and path in NAMED_LISTS:
        out = [copy.deepcopy(x) for x in base]
        index = {x.get("name"): i for i, x in enumerate(out)
                 if isinstance(x, dict) and x.get("name")}
        for item in over:
            name = item.get("name") if isinstance(item, dict) else None
            if name is not None and name in index:
                out[index[name]] = copy.deepcopy(item)
            else:
                if name is not None:
                    index[name] = len(out)
                out.append(copy.deepcopy(item))
        return out
    return copy.deepcopy(over)


def _expand_paths(obj: Any, key: str | None = None) -> Any:
    if isinstance(obj, dict):
        return {k: _expand_paths(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        if key and key.endswith(_PATH_LIST_SUFFIXES):
            return [str(expand(x)) if isinstance(x, str) else _expand_paths(x) for x in obj]
        return [_expand_paths(x) for x in obj]
    if isinstance(obj, str) and key and (key in _PATH_KEYS or key.endswith(_PATH_SUFFIXES)):
        return str(expand(obj))
    return obj


def _read_json(p: Path, what: str) -> dict:
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigError(f"{what} is not valid JSON (line {e.lineno})") from None
    except OSError as e:
        raise ConfigError(f"{what} cannot be read ({type(e).__name__})") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{what} must hold a JSON object")
    return data


def load_config(path: str | os.PathLike | None = None, *,
                public_path: str | os.PathLike | None = None) -> dict:
    """The public policy (sources.json) deep-merged with the private override.

    A MISSING override means public sources only - nothing private is indexed
    by accident. An override that EXISTS but cannot be read or parsed raises
    ConfigError: running on a partial configuration would make the service
    drop every private source it was told about."""
    pub = _read_json(Path(public_path) if public_path else PUBLIC_CONFIG, "the public config")
    ov_path = expand(path) if path else override_path()
    cfg = pub
    if ov_path.exists():
        cfg = _merge(pub, _read_json(ov_path, "the knowledge override config"))
    return _expand_paths(cfg)


# --------------------------------------------------------------- private files

def _strip_acl(p: Path) -> None:
    for name in _ACL_XATTRS:
        try:
            os.removexattr(p, name)
        except OSError:
            pass


def has_extended_acl(p: Path) -> bool:
    for name in _ACL_XATTRS:
        try:
            os.getxattr(p, name)
            return True
        except OSError:
            continue
    return False


def ensure_private_dir(p: str | os.PathLike) -> Path:
    """mkdir -p, chmod 0700 and strip any POSIX ACL (the home directory tree
    carries default ACLs granting another local user access, which a new
    directory would otherwise inherit). Best effort: never raises for the
    chmod/ACL part."""
    p = Path(p)
    p.mkdir(parents=True, exist_ok=True)
    _strip_acl(p)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def is_private(p: str | os.PathLike) -> bool:
    """No group/other permission bits and no extended ACL entries."""
    p = Path(p)
    try:
        mode = p.stat().st_mode
    except OSError:
        return False
    return (stat.S_IMODE(mode) & 0o077) == 0 and not has_extended_acl(p)


def private_file(p: str | os.PathLike) -> None:
    """chmod 0600 (and strip ACLs) on a file and its SQLite siblings."""
    p = Path(p)
    for q in (p, p.with_name(p.name + "-wal"), p.with_name(p.name + "-shm"),
              p.with_name(p.name + "-journal")):
        try:
            if q.exists():
                _strip_acl(q)
                os.chmod(q, 0o600)
        except OSError:
            pass


def _fsync_dir(d: Path) -> None:
    try:
        fd = os.open(d, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write(p: str | os.PathLike, data: bytes | str, mode: int = 0o600) -> None:
    """Write `<name>.tmp<pid>-<tid>`, fsync, rename over `p`, fsync the directory.
    A reader sees the old file or the new one, never a torn one."""
    p = Path(p)
    if isinstance(data, str):
        data = data.encode("utf-8")
    tmp = p.with_name(f"{p.name}.tmp{os.getpid()}-{threading.get_ident()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        try:
            view = memoryview(data)
            while view:
                n = os.write(fd, view)
                view = view[n:]
            os.fsync(fd)
        finally:
            os.close(fd)
        _strip_acl(tmp)
        os.chmod(tmp, mode)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _fsync_dir(p.parent)


# ---------------------------------------------------------------------- passes

@dataclass
class Pass:
    """One ingestion pass, scheduled by the service. `run(ctx)` returns counts:
    {"upserted", "skipped", "deleted", "errors": [str], ...} - never content."""
    name: str
    every_s: float
    run: Callable[[Any], dict]
    first_delay_s: float = 0.0
    deadline_s: float = 600.0
