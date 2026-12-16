"""Repositories (scripts/knowledge/DESIGN.md §6.3) -> index.db.

Git OBJECTS only - `git ls-tree` for the listing and one `git cat-file
--batch` per repo for content. Never a checkout, a fetch or any other write
in a local repository: other sessions are committing to these trees while
this runs. Every git call has a timeout and runs with GIT_OPTIONAL_LOCKS=0
and GIT_TERMINAL_PROMPT=0.

A repo is indexed only when it is listed (sources.json + the private
override): an allowlist, so no deny list of other people's code is ever
written down. Linked worktrees are never read. Mirrors are bare clones under
<home>/mirrors, fetched daily by their own pass; the service never clones.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import select
import subprocess
import time
from pathlib import Path

from .. import config
from ..chunk import chunk_for_path, chunk_plain
from ..redact import is_never_read
from .common import PRIO, Sync, doc, new_out

GIT_TIMEOUT_S = 120
CAT_TIMEOUT_S = 30
FETCH_TIMEOUT_S = 300
WORKTREE_MARKERS = ("/.claude/worktrees/", "/wt/", "/.worktrees/")
MD_EXT = {".md", ".markdown", ".mdx", ".rst", ".txt"}


class GitError(RuntimeError):
    pass


def git_env(extra: dict | None = None) -> dict:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C", GIT_PAGER="cat")
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    env.update(extra or {})
    return env


def git(gitdir, *args, timeout: float = GIT_TIMEOUT_S, env: dict | None = None) -> bytes:
    """stdout of a git command that must exit 0, read to completion."""
    try:
        cp = subprocess.run(["git", "-C", str(gitdir), *args], capture_output=True, timeout=timeout,
                            env=env or git_env(), check=False, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise GitError(f"{args[0]}: timed out") from None
    except OSError as e:
        raise GitError(f"{args[0]}: {type(e).__name__}") from None
    if cp.returncode != 0:
        raise GitError(f"{args[0]}: rc {cp.returncode}")
    return cp.stdout


# ------------------------------------------------------------------ entries

def public_repo_names() -> set[str]:
    try:
        with open(config.PUBLIC_CONFIG, encoding="utf-8") as fh:
            return {r.get("name") for r in json.load(fh)["sources"]["repos"] if isinstance(r, dict)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def entries(cfg, home=None) -> list[dict]:
    """The listed repos with visibility, class and git dir resolved. A mirror
    entry is a repo entry with a "mirror": "<owner>/<name>" key."""
    pub = public_repo_names()
    vis = config.get(cfg, "visibility", {}) or {}
    home = Path(home) if home else config.home()
    out = []
    for e in config.get(cfg, "sources.repos", []) or []:
        if not isinstance(e, dict) or not e.get("name"):
            continue
        e = dict(e)
        name = e["name"]
        if e.get("mirror"):
            e["gitdir"] = str(home / "mirrors" / f"{name}.git")
            e.setdefault("class", "mirror")
            e.setdefault("refs", ["HEAD"])
        else:
            e["gitdir"] = str(config.expand(e.get("path") or ""))
            e.setdefault("class", "retro")
            e.setdefault("refs", ["origin/master", "HEAD"])
        if not e.get("visibility"):
            e["visibility"] = (vis.get("default_public_repo", "all") if name in pub and not e.get("mirror")
                               else vis.get("default_override_repo", "admin"))
        out.append(e)
    return out


def worktree_refusal(gitdir: str) -> str | None:
    """Why this path must not be read, or None. A linked worktree is someone's
    in-progress branch, never the repo itself."""
    p = str(Path(gitdir).resolve()) + "/"
    if any(m in p for m in WORKTREE_MARKERS):
        return "linked-worktree-path"
    try:
        out = git(gitdir, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", timeout=20)
    except GitError:
        return None                          # a bare repo or an old git: the ref read will say if it is broken
    lines = out.decode("utf-8", "replace").split("\n")
    if len(lines) >= 2 and lines[0] and lines[1] and Path(lines[0]).resolve() != Path(lines[1]).resolve():
        return "linked-worktree"
    return None


def pick_ref(gitdir: str, refs: list[str]) -> tuple[str, str, str]:
    """(ref name, commit sha, status) - the newest of `refs`, i.e. the one every
    other resolvable ref is an ancestor of. When they have diverged the FIRST
    configured ref wins (origin/master: what was pushed) and status says so."""
    got = []
    for r in refs:
        try:
            sha = git(gitdir, "rev-parse", "--verify", "-q", f"{r}^{{commit}}", timeout=20).decode().strip()
            ct = int(git(gitdir, "log", "-1", "--format=%ct", sha, timeout=20).decode().strip() or 0)
        except (GitError, ValueError):
            continue
        got.append((r, sha, ct))
    if not got:
        raise GitError("no configured ref resolves")
    if len({sha for _, sha, _ in got}) == 1:
        return got[0][0], got[0][1], "ok"
    best = max(got, key=lambda x: x[2])
    for r, sha, _ in got:
        if sha == best[1]:
            continue
        try:
            git(gitdir, "merge-base", "--is-ancestor", sha, best[1], timeout=30)
        except GitError:
            return got[0][0], got[0][1], "diverged"
    return best[0], best[1], "ok"


def ls_tree(gitdir: str, commit: str) -> list[tuple[str, str, int]]:
    """[(path, blob sha, size)] for every regular file (no symlinks, no submodules)."""
    raw = git(gitdir, "ls-tree", "-r", "-l", "-z", "--full-tree", commit)
    out = []
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        f = meta.split()
        if len(f) != 4 or f[1] != b"blob" or f[0] not in (b"100644", b"100755"):
            continue
        try:
            size = int(f[3])
        except ValueError:
            continue
        out.append((path.decode("utf-8", "surrogateescape"), f[2].decode(), size))
    return out


def changed_since(gitdir: str, since: str, commit: str) -> set[str]:
    raw = git(gitdir, "diff", "--name-only", "--no-renames", "-z", since, commit)
    return {p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p}


# ---------------------------------------------------------------- selection

def _expand_glob(pat: str) -> set[str]:
    """'**/' also matches zero directories."""
    pats, todo = set(), [pat]
    while todo:
        p = todo.pop()
        if p in pats:
            continue
        pats.add(p)
        if p.startswith("**/"):
            todo.append(p[3:])
        i = p.find("/**/")
        while i >= 0:
            todo.append(p[:i] + "/" + p[i + 4:])
            i = p.find("/**/", i + 1)
    return pats


def glob_match(path: str, globs) -> bool:
    return any(fnmatch.fnmatchcase(path, p) for g in globs or () for p in _expand_glob(g))


def generic_skip(path: str, size: int, cfg) -> str | None:
    """Why the generic rules (§6.3) drop this path, or None."""
    ge = config.get(cfg, "generic_excludes", {}) or {}
    parts = path.split("/")
    vendor = set(ge.get("vendor_dirs") or ())
    if any(p in vendor for p in parts[:-1]):
        return "vendor"
    base = parts[-1]
    low = base.lower()
    if base in set(ge.get("lockfiles") or ()):
        return "lockfile"
    if any(low.endswith(s) for s in ge.get("minified_suffixes") or ()):
        return "minified"
    ext = os.path.splitext(low)[1]
    if ext in {e.lower() for e in ge.get("data_exts") or ()}:
        return "data"
    limit = int(ge.get("max_json_bytes", 204800)) if ext == ".json" else int(ge.get("max_bytes", 1 << 20))
    if size > limit:
        return "size"
    if is_never_read(path, cfg=cfg):
        return "never-read"
    return None


def selected(path: str, size: int, e: dict, cfg, changed: set[str] | None) -> bool:
    if generic_skip(path, size, cfg):
        return False
    if e.get("include") or e.get("include_changed_since"):
        if not (glob_match(path, e.get("include")) or (changed is not None and path in changed)):
            return False
    if glob_match(path, e.get("exclude")) and not glob_match(path, e.get("exclude_except")):
        return False
    return True


# ------------------------------------------------------------------ cat-file

class CatFile:
    """One `git cat-file --batch`; every read is bounded by a deadline."""

    def __init__(self, gitdir: str, timeout: float = CAT_TIMEOUT_S):
        self.gitdir, self.timeout = gitdir, timeout
        self.p = subprocess.Popen(["git", "-C", gitdir, "cat-file", "--batch"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=git_env())
        self.buf = b""

    def _fill(self, deadline: float) -> None:
        left = deadline - time.monotonic()
        if left <= 0:
            raise GitError("cat-file: timed out")
        r, _, _ = select.select([self.p.stdout], [], [], left)
        if not r:
            raise GitError("cat-file: timed out")
        chunk = os.read(self.p.stdout.fileno(), 1 << 20)
        if not chunk:
            raise GitError("cat-file: closed")
        self.buf += chunk

    def get(self, sha: str) -> bytes | None:
        """The blob's bytes, or None when git answers `missing`."""
        deadline = time.monotonic() + self.timeout
        try:
            self.p.stdin.write(sha.encode() + b"\n")
            self.p.stdin.flush()
        except (BrokenPipeError, OSError):
            raise GitError("cat-file: closed") from None
        while b"\n" not in self.buf:
            self._fill(deadline)
        header, _, self.buf = self.buf.partition(b"\n")
        f = header.split()
        if len(f) == 2 and f[1] == b"missing":
            return None
        if len(f) != 3 or f[0].decode() != sha:
            raise GitError("cat-file: out of step")
        n = int(f[2])
        while len(self.buf) < n + 1:
            self._fill(deadline)
        data, self.buf = self.buf[:n], self.buf[n + 1:]
        return data

    def close(self) -> None:
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait(timeout=5)


def decode(data: bytes) -> str | None:
    if b"\0" in data[:8000]:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")      # 1990s Windows sources
    return text.replace("\r\n", "\n")


# ---------------------------------------------------------------------- run

def doc_class(e: dict, path: str) -> tuple[str, int]:
    """(wclass, prio) from the repo's class and the file type."""
    cls = e.get("class")
    if cls == "mirror":
        return "mirror", PRIO["mirror"]
    if cls == "own":
        return "repo-own", PRIO["own"]
    if os.path.splitext(path.lower())[1] in MD_EXT:
        return "repo-md", PRIO["md"]
    return "repo-code", PRIO["code"]


def _cfg_sig(e: dict, cfg) -> str:
    """What a doc's rendering depends on besides the blob: change it and every
    doc of the repo is rewritten once."""
    keep = {k: e.get(k) for k in ("class", "visibility")}
    keep["max_chars"] = config.get(cfg, "chunk.max_chars", 1000)
    keep["heading_max"] = config.get(cfg, "chunk.heading_max", 160)
    return hashlib.sha1(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:12]


def index_repo(ctx, e: dict, out: dict, *, floor: float | None = None) -> dict:
    name, gitdir = e["name"], e["gitdir"]
    st = ctx.state.setdefault(name, {})
    status = {"ref": None, "commit": None, "status": None, "files": 0, "failed_reads": 0}
    out["repos"][name] = status
    if not Path(gitdir).exists():
        status["status"] = "missing"
        out["errors"].append(f"repo:{name}:missing")
        return status
    why = worktree_refusal(gitdir)
    if why:
        status["status"] = why
        out["errors"].append(f"repo:{name}:{why}")
        return status
    try:
        ref, commit, rstat = pick_ref(gitdir, list(e.get("refs") or ["HEAD"]))
        listing = ls_tree(gitdir, commit)
    except GitError as err:
        status["status"] = "unreadable"
        out["errors"].append(f"repo:{name}:{err}")
        return status
    status.update(ref=ref, commit=commit[:12], status=rstat)
    complete = True
    changed = None
    if e.get("include_changed_since"):
        try:
            changed = changed_since(gitdir, e["include_changed_since"], commit)
        except GitError as err:
            complete = False                 # the selection is partial: index what we can, delete nothing
            out["errors"].append(f"repo:{name}:changed-since-{err}")
    sig = _cfg_sig(e, ctx.cfg)
    if st.get("cfg") != sig:
        st["files"] = {}
        st["cfg"] = sig
    files: dict = st.setdefault("files", {})
    mc = int(config.get(ctx.cfg, "chunk.max_chars", 1000) or 1000)
    s = Sync(ctx, f"repo:{name}:", out, floor=floor)
    cat = None
    todo = sorted((p, b, n) for p, b, n in listing if selected(p, n, e, ctx.cfg, changed))
    status["files"] = len(todo)
    try:
        for path, blob, _size in todo:
            if ctx.stop.is_set() or ctx.deadline_passed():
                complete = False
                break
            ref_ = f"repo:{name}:{path}"
            prev = files.get(path)
            if prev == "-" + blob:                # known binary or empty: not indexed, not fetched again
                continue
            if prev == blob and ref_ in s.existing:
                s.keep(ref_)
                out["skipped"] += 1
                continue
            data = None
            for attempt in (1, 2):
                try:
                    if cat is None:
                        cat = CatFile(gitdir)
                    data = cat.get(blob)
                    break
                except (GitError, OSError, ValueError):
                    if cat is not None:
                        cat.close()
                        cat = None
                    if attempt == 2:
                        data = None
            if data is None:
                status["failed_reads"] += 1
                if ref_ in s.existing:
                    s.keep(ref_)              # a failed read keeps the previous doc
                continue
            text = decode(data)
            if text is None:
                files[path] = "-" + blob
                continue
            wclass, prio = doc_class(e, path)
            d = doc(ref_, source="repo", corpus=f"repo:{name}", title=f"{name}:{path}", wclass=wclass,
                    visibility=e["visibility"], trusted=1, inject=1, meta={"repo": name, "path": path, "blob": blob})
            chunks = chunk_for_path(path, text, heading_prefix=f"{name}:{path}", max_chars=mc)
            if not chunks and text.strip():      # e.g. a markdown file that is only a heading
                chunks = chunk_plain(text, heading_prefix=f"{name}:{path}", max_chars=mc)
            if not chunks:
                files[path] = "-" + blob
                continue
            if s.put(d, chunks, prio=prio):
                files[path] = blob
    finally:
        if cat is not None:
            cat.close()
    listed = {p for p, _, _ in listing}
    for p in [p for p in files if p not in listed]:
        del files[p]
    s.close(complete=complete)
    return status


def run(ctx, *, only: str | None = None, floor: float | None = None) -> dict:
    out = new_out(repos={})
    for e in entries(ctx.cfg, ctx.home):
        if only and e["name"] != only:
            continue
        if ctx.stop.is_set() or ctx.deadline_passed():
            break
        index_repo(ctx, e, out, floor=floor)
    return out


# ------------------------------------------------------------------ mirrors

def ssh_env() -> dict:
    return git_env({"GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=20"})


def run_mirrors_fetch(ctx) -> dict:
    """Daily `git fetch --prune` of every mirror. A failed fetch keeps the
    mirror and its docs; status records last_ok / last_error per mirror."""
    out = new_out(mirrors={})
    for e in entries(ctx.cfg, ctx.home):
        if not e.get("mirror"):
            continue
        name, gd = e["name"], e["gitdir"]
        st = ctx.state.setdefault(name, {})
        if not Path(gd).exists():
            st["last_error"] = "not cloned (retro_knowledge.py mirrors --clone-missing)"
        else:
            try:
                git(gd, "fetch", "--prune", "--quiet", "origin", timeout=FETCH_TIMEOUT_S, env=ssh_env())
                st["last_ok"] = time.time()
                st.pop("last_error", None)
            except GitError as err:
                st["last_error"] = f"{err} at {time.strftime('%Y-%m-%d %H:%M')}"
                out["errors"].append(f"mirror:{name}:{err}")
        out["mirrors"][name] = {"last_ok": st.get("last_ok"), "last_error": st.get("last_error")}
    return out


def passes(cfg) -> list:
    P = config.Pass
    return [P("repos", float(config.get(cfg, "intervals.repos_s", 1800) or 1800), run,
              first_delay_s=120, deadline_s=1500),
            P("mirrors-fetch", float(config.get(cfg, "intervals.mirrors_fetch_s", 86400) or 86400),
              run_mirrors_fetch, first_delay_s=300, deadline_s=1800)]
