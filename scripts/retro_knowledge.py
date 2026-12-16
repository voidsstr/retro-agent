#!/usr/bin/env python3
"""retro_knowledge.py - the operator's CLI for the retro chat's shared
knowledge store (scripts/knowledge/DESIGN.md §12.8, scripts/README-knowledge.md).

    serve                                   the service (the systemd unit runs this)
    status [--json]                         what the service reports (counts only)
    search <query> [--audience all|admin] [--key K] [--source S] [--k N] [--json]
    get <ref> [--audience] [--key K] [--max-chars N]
    remember <text> [--tags a,b]            an operator note every chat can find
    forget --ref R | --key K                remove one item / a whole chat key
    list [--key K] [--source S] [--since 7d|YYYY-MM-DD] [--prefix P] [--limit N] [--json]
    export --key K [--out FILE]             every chat-derived item of one key, as JSON lines
    export-shareable FILE                   memory.db holding only visibility='all' docs (share backup)
    ingest <source|pass|all> [--force-deletes]
    reembed                                 drop every vector; the service re-embeds
    mirrors [--fetch | --add owner/name | --fix-remotes | --clone-missing]
    literals [--refresh | --accept]         reload redaction literals / accept a count drop
    eval [--private] [--json]               retrieval quality + injection-gate calibration
    audit [--json] [--no-vault]             every stored text re-checked for secrets: must be 0

Write ops go through the service's socket when it answers; otherwise they
take the writer lock in-process (refused while a service holds it).
Read ops (status, search, get, list, export) never need the lock.

Stdlib at import: `export-shareable` and the read paths run under the
system python; `serve`, `eval` and `audit` import more as they need it.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

MIRROR_REFSPEC = "+refs/heads/*:refs/heads/*"
MIRROR_REFSPECS_OK = (MIRROR_REFSPEC, "+refs/*:refs/*")


# ------------------------------------------------------------------ socket

def sock_request(req: dict, timeout: float = 10.0) -> dict | None:
    """One request to the service, or None when no service answers."""
    from knowledge import config
    path = config.sock_path()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(path))
            s.sendall((json.dumps(req) + "\n").encode("utf-8"))
            buf = bytearray()
            while b"\n" not in buf:
                got = s.recv(65536)
                if not got:
                    break
                buf += got
        return json.loads(bytes(buf).split(b"\n", 1)[0].decode("utf-8"))
    except (OSError, ValueError):
        return None


def service_up() -> bool:
    r = sock_request({"op": "ping"}, timeout=3.0)
    return bool(r and r.get("ok"))


def write_op(req: dict, *, timeout: float = 30.0, vault: bool = False) -> dict:
    """Through the socket when the service answers, else in-process under the
    writer lock (refused when it is held)."""
    if service_up():
        r = sock_request(req, timeout=timeout)
        return r if r is not None else {"ok": False, "error": "the service stopped answering"}
    from knowledge import config, service
    try:
        cfg = config.load_config()
    except config.ConfigError as e:
        return {"ok": False, "error": f"config: {e}"}
    svc = service.Service(cfg)
    try:
        svc.open_oneshot(vault=vault)
    except service.StartError as e:
        return {"ok": False, "error": str(e)}
    try:
        return svc.handle(req)
    finally:
        svc.close_oneshot()


def _open_ro():
    """Both stores read-only (a missing one is skipped)."""
    from knowledge import config
    from knowledge.store import Store
    stores = {}
    for role in ("memory", "index"):
        p = config.db_path(role)
        if p.is_file():
            stores[role] = Store(p, role=role, readonly=True, timeout=2.0)
    return stores


def _since(v: str | None) -> float | None:
    if not v:
        return None
    v = v.strip()
    if v.endswith("d") and v[:-1].isdigit():
        return time.time() - int(v[:-1]) * 86400
    if v.endswith("h") and v[:-1].isdigit():
        return time.time() - int(v[:-1]) * 3600
    return time.mktime(time.strptime(v, "%Y-%m-%d"))


def _when(ts) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"


def _print(obj, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


# ---------------------------------------------------------------- commands

def cmd_serve(a) -> int:
    from knowledge import service
    return service.main(["serve"])


def _age(ts) -> str:
    if not ts:
        return "never"
    s = max(0, int(time.time() - float(ts)))
    return f"{s}s ago" if s < 120 else f"{s // 60}m ago" if s < 7200 else f"{s // 3600}h ago"


DIGEST_STOPS = (("disabled", "switched off"), ("paused", "chat writes paused"),
                ("busy", "a chat was using the model"), ("unavailable", "the model server did not answer"))


def _digest_counts(d: dict) -> str:
    """The last digests pass, as `status` shows it: how many chats it
    digested of those due, and why it stopped early if it did."""
    if not d:
        return ""
    s = f"  last pass: digested {d.get('digested', 0)} of {d.get('candidates', 0)} chat(s) due"
    if d.get("skipped"):
        s += f", {d['skipped']} skipped"
    why = [w for k, w in DIGEST_STOPS if d.get(k)]
    return s + (f" - stopped: {why[0]}" if why else "")


def cmd_status(a) -> int:
    from knowledge import config
    r = sock_request({"op": "status"}, timeout=5.0)
    st = r.get("status") if r and r.get("ok") else None
    origin = "socket"
    if st is None:
        try:
            st = json.loads(config.status_path().read_text(encoding="utf-8"))
            origin = f"status file (service not answering), written {_age(st.get('ts'))}"
        except (OSError, ValueError):
            print("retro-knowledge: no service answers and no status file was found")
            return 1
    if a.json:
        _print(st, True)
        return 0
    emb = st.get("embedder") or {}
    red = st.get("redaction") or {}
    print(f"retro-knowledge [{origin}]: phase {st.get('phase')}, code {st.get('code_rev')}, "
          f"home {'private' if st.get('home_private') else 'NOT PRIVATE'}")
    print(f"  {st.get('docs', 0)} docs, {st.get('chunks', 0)} chunks, {st.get('embedded_pct', 0)}% embedded "
          f"({st.get('todo', 0)} queued); embedder {emb.get('state')} {emb.get('model') or ''}"
          + (f" ({emb.get('reason')})" if emb.get("reason") else ""))
    print(f"  redaction {red.get('state')}; literals {red.get('literals')}; vault {red.get('vault')}"
          + (f"; PROBLEMS {red.get('problems')}" if red.get("problems") else ""))
    sp = st.get("spool") or {}
    print(f"  spool: {sp.get('pending', 0)} pending, {sp.get('bad', 0)} bad; socket "
          f"{'up' if (st.get('socket') or {}).get('ok') else 'DOWN'}")
    for name, s in sorted((st.get("sources") or {}).items()):
        err = f"  LAST ERROR {s.get('last_error')} ({_age(s.get('last_error_ts'))})" if s.get("last_error") else ""
        run = f"  RUNNING since {_age(s.get('running_since'))}" if s.get("running_since") else ""
        took = f"{s['last_pass_s']}s" if s.get("last_pass_s") is not None else "-"
        did = _digest_counts(st.get("digests") or {}) if name == "digests" else ""
        print(f"  {name:15s} ok {_age(s.get('last_ok')):>9s}  {took}{did}{run}{err}")
    for name, r_ in sorted((st.get("repos") or {}).items()):
        print(f"  repo {name}: {r_.get('status')} {r_.get('ref')}@{r_.get('commit')} files={r_.get('files')}")
    for name, m in sorted((st.get("mirrors") or {}).items()):
        if m.get("last_error"):
            print(f"  mirror {name}: {m.get('last_error')}")
    return 0 if st.get("phase") in ("ready", "degraded") else 1


def _search(q: str, a) -> dict:
    req = {"op": "search", "q": q, "k": a.k, "audience": a.audience, "caller_key": a.key,
           "sources": a.source or None, "purpose": a.purpose}
    r = sock_request(req, timeout=10.0)
    if r is not None and r.get("ok"):
        return r
    from knowledge import config, search as ksearch
    stores = _open_ro()
    if not stores:
        return {"ok": False, "error": "no knowledge database"}
    res = ksearch.search(stores, None, None, q, k=a.k, audience=a.audience, caller_key=a.key,
                         sources=a.source or None, purpose=a.purpose, cfg=config.load_config(),
                         deadline_s=5.0)
    res["ok"] = True
    res["mode"] = "keyword-direct"
    return res


def cmd_search(a) -> int:
    res = _search(" ".join(a.query), a)
    if a.json:
        _print(res, True)
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print(f"search failed: {res.get('error')}")
        return 1
    print(f"mode {res.get('mode')}, {len(res.get('hits') or [])} hit(s), {res.get('ms')} ms"
          + (f", skipped {res['skipped']}" if res.get("skipped") else ""))
    for i, h in enumerate(res.get("hits") or [], 1):
        cos = f" cos {h['cos']:.3f}" if isinstance(h.get("cos"), (int, float)) else ""
        print(f"[{i}] {h.get('cite') or h.get('ref')} - {h.get('label')}  (score {h.get('score', 0):.4f}{cos})")
        text = " ".join(str(h.get("text") or "").split())
        print(f"    {text[:300]}")
    return 0


def cmd_get(a) -> int:
    req = {"op": "get", "ref": a.ref, "audience": a.audience, "caller_key": a.key, "max_chars": a.max_chars}
    r = sock_request(req, timeout=10.0)
    if r is None:
        from knowledge import search as ksearch
        ref, around = ksearch.split_ref(a.ref)
        stores = _open_ro()
        from knowledge.store import role_for_ref
        st = stores.get(role_for_ref(ref))
        doc = st.doc(ref, audience=a.audience, caller_key=a.key) if st else None
        r = {"ok": True, "doc": ksearch.render_doc(doc, around=around, max_chars=a.max_chars)} if doc \
            else {"ok": False, "error": "not found"}
    if a.json or not r.get("ok"):
        _print(r, True) if a.json else print(r.get("error"))
        return 0 if r.get("ok") else 1
    d = r["doc"]
    print(f"{d.get('ref')} - {d.get('label')}")
    if d.get("line_start"):
        print(f"(lines {d.get('line_start')}-{d.get('line_end')})")
    print(d.get("text") or "")
    return 0


def cmd_remember(a) -> int:
    tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
    r = write_op({"op": "note", "key": "operator", "by": "operator", "text": " ".join(a.text), "tags": tags})
    print(f"remembered as {r['ref']}" if r.get("ok") else f"not remembered: {r.get('error') or r.get('result')}")
    return 0 if r.get("ok") else 1


def cmd_forget(a) -> int:
    if bool(a.ref) == bool(a.key):
        print("forget needs exactly one of --ref or --key")
        return 2
    req = {"op": "forget", "ref": a.ref} if a.ref else {"op": "forget", "key": a.key}
    r = write_op(req)
    print(json.dumps(r, default=str))
    return 0 if r.get("ok") else 1


def cmd_list(a) -> int:
    from knowledge import search as ksearch
    stores = _open_ro()
    rows = []
    for st in stores.values():
        rows += st.list_docs(source=a.source, key=a.key, since=_since(a.since), prefix=a.prefix,
                             limit=a.limit)
    rows.sort(key=lambda d: (d.get("ts") is None, -(d.get("ts") or 0)))
    rows = rows[:a.limit]
    if a.json:
        _print([{k: d.get(k) for k in ("ref", "source", "corpus", "key", "ts", "visibility", "trusted")}
                | {"label": ksearch.label_for(d)} for d in rows], True)
        return 0
    for d in rows:
        print(f"{_when(d.get('ts'))}  {d.get('ref')}  - {ksearch.label_for(d)} [{d.get('visibility')}]")
    print(f"({len(rows)} shown)")
    return 0


def cmd_export(a) -> int:
    stores = _open_ro()
    st = stores.get("memory")
    if st is None:
        print("no memory database")
        return 1
    rows = st.list_docs(key=a.key, limit=1_000_000)
    out = open(a.out, "w", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) if a.out else sys.stdout
    try:
        for d in sorted(rows, key=lambda d: (d.get("ts") or 0, d.get("ref") or "")):
            full = st.doc(d["ref"], unfiltered=True) or {}
            out.write(json.dumps({k: full.get(k) for k in ("ref", "source", "key", "ts", "title", "visibility", "text")},
                                 ensure_ascii=False) + "\n")
    finally:
        if a.out:
            out.close()
    if a.out:
        print(f"{len(rows)} item(s) written to {a.out}")
    return 0


def export_shareable(src_db: Path, dest: Path) -> dict:
    """§11.5: a copy of memory.db holding only visibility='all' docs and the
    tombstones - no vectors, no todo, no meta values beyond the schema. The
    copy is built 0600 beside the destination, VACUUMed (so deleted rows
    leave no free pages behind) and renamed into place. Stdlib only."""
    dest = Path(dest)
    fd, tmp = tempfile.mkstemp(prefix=".knowledge-share-", suffix=".db", dir=str(dest.parent))
    os.close(fd)
    os.chmod(tmp, 0o600)
    try:
        src = sqlite3.connect(f"{Path(src_db).absolute().as_uri()}?mode=ro", uri=True, timeout=30)
        dst = sqlite3.connect(tmp, isolation_level=None)      # explicit transactions only
        try:
            src.backup(dst)
        finally:
            src.close()
        try:
            dst.execute("PRAGMA foreign_keys=ON")
            dst.execute("PRAGMA secure_delete=ON")
            n_drop = dst.execute("SELECT count(*) FROM docs WHERE visibility != 'all'").fetchone()[0]
            dst.execute("BEGIN IMMEDIATE")
            try:
                dst.execute("DELETE FROM docs WHERE visibility != 'all'")
                dst.execute("DELETE FROM vecs")
                dst.execute("DELETE FROM todo")
                # Chat keys that left with their docs leave no session marks behind;
                # meta (embedder identity, literal COUNTS) is rebuilt by a restore.
                dst.execute("DELETE FROM sessions WHERE key NOT IN"
                            " (SELECT DISTINCT key FROM docs WHERE key IS NOT NULL)")
                dst.execute("DELETE FROM meta")
                dst.execute("COMMIT")
            except BaseException:
                dst.execute("ROLLBACK")
                raise
            dst.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
            dst.execute("PRAGMA journal_mode=DELETE")
            dst.execute("VACUUM")
            kept = dst.execute("SELECT count(*) FROM docs").fetchone()[0]
            leftover = dst.execute("SELECT count(*) FROM docs WHERE visibility != 'all'").fetchone()[0]
            chunks = dst.execute("SELECT count(*) FROM chunks").fetchone()[0]
            orphans = dst.execute("SELECT count(*) FROM chunks WHERE doc_id NOT IN (SELECT id FROM docs)").fetchone()[0]
        finally:
            dst.close()
        if leftover or orphans:
            raise RuntimeError("export check failed: non-shareable rows survived")
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return {"docs": kept, "chunks": chunks, "dropped_docs": n_drop}


def cmd_export_shareable(a) -> int:
    from knowledge import config
    src = config.db_path("memory")
    if not src.is_file():
        print("no memory database")
        return 1
    try:
        r = export_shareable(src, Path(a.file))
    except (OSError, sqlite3.Error, RuntimeError) as e:
        print(f"export failed ({type(e).__name__}: {e})")
        return 1
    print(f"shareable export: {r['docs']} doc(s), {r['chunks']} chunk(s); {r['dropped_docs']} non-shareable doc(s) left out")
    return 0


def cmd_ingest(a) -> int:
    r = write_op({"op": "ingest", "source": a.source, "force": bool(a.force_deletes)}, timeout=3600.0)
    print(json.dumps(r, indent=2, default=str))
    return 0 if r.get("ok") else 1


def cmd_reembed(a) -> int:
    r = write_op({"op": "reembed"})
    print(json.dumps(r, default=str))
    return 0 if r.get("ok") else 1


def _git(*args, timeout=600, env_extra=None) -> tuple[int, str]:
    import subprocess
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
               GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=20", **(env_extra or {}))
    try:
        p = subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, type(e).__name__
    out, err = (p.stdout or "").strip(), (p.stderr or "").strip()
    if p.returncode == 0:
        return 0, out.splitlines()[-1] if out else ""
    msg = err or out
    return p.returncode, msg.splitlines()[-1] if msg else f"exit {p.returncode}"


def _mirror_url(spec: str) -> str:
    return f"git@github.com:{spec}.git"


def _clone_mirror(name: str, spec: str, gitdir: Path) -> tuple[bool, str]:
    from knowledge import config
    config.ensure_private_dir(gitdir.parent)
    rc, msg = _git("clone", "--bare", "--quiet", _mirror_url(spec), str(gitdir), timeout=1800)
    if rc != 0:
        return False, msg
    rc, msg = _git("-C", str(gitdir), "config", "remote.origin.fetch", MIRROR_REFSPEC)
    return rc == 0, msg or "cloned"


def cmd_mirrors(a) -> int:
    from knowledge import config
    from knowledge.sources import repos
    if a.fetch:
        r = write_op({"op": "mirrors", "action": "fetch"}, timeout=3600.0)
        print(json.dumps(r, indent=2, default=str))
        return 0 if r.get("ok") else 1
    home = config.home()
    if a.add:
        spec = a.add.strip()
        if spec.count("/") != 1:
            print("--add takes owner/name")
            return 2
        name = spec.split("/", 1)[1]
        gd = home / "mirrors" / f"{name}.git"
        if gd.exists():
            print(f"{gd} already exists")
        else:
            ok, msg = _clone_mirror(name, spec, gd)
            print(f"{name}: {'cloned' if ok else 'FAILED'} {msg}")
            if not ok:
                return 1
        print("add this entry to sources.repos in the private override, then `ingest repos`:")
        print(json.dumps({"name": name, "mirror": spec, "class": "own", "visibility": "admin"}))
        return 0
    cfg = config.load_config()
    bad = 0
    for e in repos.entries(cfg, home):
        if not e.get("mirror"):
            continue
        name, spec, gd = e["name"], e["mirror"], Path(e["gitdir"])
        if not gd.exists():
            if a.clone_missing:
                ok, msg = _clone_mirror(name, spec, gd)
                print(f"{name}: {'cloned' if ok else 'FAILED'} {msg}")
                bad += 0 if ok else 1
            else:
                print(f"{name}: not cloned (use --clone-missing)")
            continue
        if a.fix_remotes:
            want = _mirror_url(spec)
            rc, cur = _git("-C", str(gd), "config", "--get", "remote.origin.url")
            if cur != want:
                _git("-C", str(gd), "config", "remote.origin.url", want)
            rc, ref = _git("-C", str(gd), "config", "--get", "remote.origin.fetch")
            ref_ok = ref in MIRROR_REFSPECS_OK          # a --mirror clone's +refs/*:refs/* also updates branches
            if not ref_ok:
                _git("-C", str(gd), "config", "remote.origin.fetch", MIRROR_REFSPEC)
            print(f"{name}: remote {'fixed' if cur != want or not ref_ok else 'ok'}")
        else:
            print(f"{name}: present ({gd})")
    return 1 if bad else 0


def cmd_literals(a) -> int:
    action = "accept" if a.accept else "refresh"
    r = write_op({"op": "literals", "action": action}, timeout=900.0)
    print(json.dumps(r, indent=2, default=str))
    return 0 if r.get("ok") and not r.get("paused") else 1


def cmd_eval(a) -> int:
    from knowledge import evalrun
    return evalrun.main((["--private"] if a.private else []) + (["--json"] if a.json else []))


def cmd_audit(a) -> int:
    """Every stored chunk heading/text, doc title and meta in both DBs,
    re-checked with the patterns and the current literal values (local + the
    vault unless --no-vault). Reports refs and counts only. Must be 0."""
    from knowledge import config
    from knowledge.redact import Redactor, load_local_literals, load_vault_literals
    cfg = config.load_config()
    red = Redactor.from_config(cfg)
    loaded = {}
    for src, vals in load_local_literals(cfg).items():
        loaded[src] = f"FAILED ({type(vals).__name__})" if isinstance(vals, BaseException) else red.set_literals(src, vals)
    if not a.no_vault:
        got = load_vault_literals(cfg)
        loaded["vault"] = f"unavailable ({type(got).__name__})" if isinstance(got, BaseException) else red.set_literals("vault", got)
    stores = _open_ro()
    findings: dict[str, int] = {}
    scanned = {"chunks": 0, "docs": 0}
    for role, st in stores.items():
        after = 0
        refs_of: dict[int, str] = {}
        while True:
            rows = st.scan_chunks(after, 2000)
            if not rows:
                break
            for cid, heading, text in rows:
                after = cid
                scanned["chunks"] += 1
                if red.redact(text)[1] or (heading and red.redact(heading)[1]):
                    refs_of[cid] = ""
        if refs_of:
            for cid, c in st.chunks(list(refs_of)).items():
                k = f"{role}:chunk:{c.get('ref') or cid}"
                findings[k] = findings.get(k, 0) + 1
        after = 0
        while True:
            rows = st.scan_docs(after, 2000)
            if not rows:
                break
            for d in rows:
                after = d["id"]
                scanned["docs"] += 1
                # meta was redacted value by value at ingest: check it the same way
                # (a JSON string of it trips the key=value patterns on its keys)
                if (d.get("title") and red.redact(d["title"])[1]) \
                        or red.redact_obj(d.get("meta") or {}, entropy=False)[1]:
                    findings[f"{role}:doc:{d['ref']}"] = findings.get(f"{role}:doc:{d['ref']}", 0) + 1
    res = {"scanned": scanned, "literals": loaded, "findings": len(findings), "items": sorted(findings)[:200]}
    if a.json:
        _print(res, True)
    else:
        print(f"audit: {scanned['chunks']} chunks, {scanned['docs']} docs scanned; literals {loaded}")
        print(f"audit: {len(findings)} finding(s)")
        for k in sorted(findings)[:200]:
            print(f"  {k}")
    return 1 if findings else 0


# -------------------------------------------------------------------- main

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="retro_knowledge.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve").set_defaults(fn=cmd_serve)
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("search")
    s.add_argument("query", nargs="+")
    s.add_argument("--audience", choices=("all", "admin"), default="admin")
    s.add_argument("--key", default=None)
    s.add_argument("--source", action="append", default=None)
    s.add_argument("--k", type=int, default=8)
    s.add_argument("--purpose", default="tool")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)
    s = sub.add_parser("get")
    s.add_argument("ref")
    s.add_argument("--audience", choices=("all", "admin"), default="admin")
    s.add_argument("--key", default=None)
    s.add_argument("--max-chars", type=int, default=6000)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_get)
    s = sub.add_parser("remember")
    s.add_argument("text", nargs="+")
    s.add_argument("--tags", default="")
    s.set_defaults(fn=cmd_remember)
    s = sub.add_parser("forget")
    s.add_argument("--ref")
    s.add_argument("--key")
    s.set_defaults(fn=cmd_forget)
    s = sub.add_parser("list")
    s.add_argument("--key")
    s.add_argument("--source")
    s.add_argument("--since")
    s.add_argument("--prefix")
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("export")
    s.add_argument("--key", required=True)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("export-shareable")
    s.add_argument("file")
    s.set_defaults(fn=cmd_export_shareable)
    s = sub.add_parser("ingest")
    s.add_argument("source")
    s.add_argument("--force-deletes", action="store_true",
                   help="allow this run to delete more than the deletion floor (20%%) of a source")
    s.set_defaults(fn=cmd_ingest)
    sub.add_parser("reembed").set_defaults(fn=cmd_reembed)
    s = sub.add_parser("mirrors")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--fetch", action="store_true")
    g.add_argument("--add", metavar="OWNER/NAME")
    g.add_argument("--fix-remotes", action="store_true")
    g.add_argument("--clone-missing", action="store_true")
    s.set_defaults(fn=cmd_mirrors)
    s = sub.add_parser("literals")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--refresh", action="store_true")
    g.add_argument("--accept", action="store_true")
    s.set_defaults(fn=cmd_literals)
    s = sub.add_parser("eval")
    s.add_argument("--private", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_eval)
    s = sub.add_parser("audit")
    s.add_argument("--json", action="store_true")
    s.add_argument("--no-vault", action="store_true")
    s.set_defaults(fn=cmd_audit)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return int(a.fn(a) or 0)


if __name__ == "__main__":
    sys.exit(main())
