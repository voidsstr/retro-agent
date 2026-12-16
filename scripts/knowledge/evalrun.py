"""Retrieval eval + injection-gate calibration (DESIGN.md §12.9).

    retro_knowledge.py eval [--private] [--json]

A hit is RELEVANT when its doc ref equals a case's `ref` (or starts with its
`ref_prefix`) AND `contains` (optional) occurs in that chunk's FULL heading +
text - compared case-insensitively with whitespace collapsed on both sides,
never by chunk id. Hits come from the running service when it answers with
its embedder ready (the real system), else from an in-process search over
read-only stores (hybrid when fastembed loads, keyword otherwise); the
relevance check always reads the stored chunk itself.

Reported: recall@5 / recall@10 per mode for answerable, identifier and
cross_chat cases; for each min_cos from 0.55 to 0.75 (step 0.01) the share of
answerable cases with a RELEVANT hit passing the full injection gate
(should_inject + gate_pass, purpose inject-local), the same share of the
answerable cases the search REACHED (a relevant hit among the k an injection
considers), and the share of no_answer cases where ANY hit passes. Of the
thresholds with <= 10 % no_answer injected and >= 85 % of the reached cases
kept, it chooses the one keeping the most reached cases, then injecting the
fewest no_answer cases; of thresholds tied on both, the middle one (the lower
middle for an even count), the furthest from where either count changes. It
exits 1 when none qualifies. The threshold is judged on the reached cases
because the gate cannot keep an answer the search never found: judged on every
answerable case, no threshold could qualify while recall@4 is under 85 %.

A search can come back PARTIAL: cut off by its deadline (the service searches
under the production 1.5 s budget), hit by a store error, or never answered by
the service. Such a case counts as whatever the partial hits say, so each one is
reported by case number with the reason; and when any of the gate's own searches
was partial no threshold is chosen (exit 1). A busy service measures its load,
not its ranking: on 2026-12-16 a run started the minute the embedding backfill
finished scored recall@5 0.786 where the four runs after it scored 0.839.
Queries and hits are never logged; the report names case numbers.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import config
from . import search as ksearch

PUBLIC_EVAL = Path(__file__).resolve().parent / "eval.json"
THRESHOLDS = [round(0.55 + i * 0.01, 2) for i in range(21)]
MAX_NO_ANSWER = 0.10
MIN_KEPT = 0.85
RECALL_KINDS = ("answerable", "identifier", "cross_chat")
_WS = re.compile(r"\s+")


def norm(s) -> str:
    return _WS.sub(" ", str(s or "")).strip().lower()


def load_cases(cfg: dict, private: bool) -> list[dict]:
    cases = list(json.loads(PUBLIC_EVAL.read_text(encoding="utf-8"))["cases"])
    if private:
        p = config.get(cfg, "eval.private_path")
        if not p:
            raise FileNotFoundError("no eval.private_path in the override config")
        cases += list(json.loads(config.expand(p).read_text(encoding="utf-8"))["cases"])
    return cases


def relevant(ref: str, full_text: str, spec: dict) -> bool:
    want, pre = spec.get("ref"), spec.get("ref_prefix")
    if want is None and pre is None:
        return False
    if want is not None and ref != want:
        return False
    if pre is not None and not str(ref).startswith(pre):
        return False
    c = spec.get("contains")
    return not c or norm(c) in norm(full_text)


class _Chunks:
    """Full chunk heading + text by (db, chunk id), from read-only stores."""

    def __init__(self, stores: dict):
        self.stores = stores
        self.cache: dict[tuple, str] = {}

    def text(self, db: str, cid: int) -> str:
        k = (db, int(cid))
        if k not in self.cache:
            st = self.stores.get(db)
            c = st.chunk(int(cid)) if st else None
            self.cache[k] = "" if c is None else (c.get("heading") or "") + "\n" + (c.get("text") or "")
        return self.cache[k]


def first_relevant_rank(hits: list[dict], specs: list[dict], chunks: _Chunks) -> int | None:
    for i, h in enumerate(hits, 1):
        full = chunks.text(h.get("db"), h.get("chunk_id"))
        if any(relevant(str(h.get("ref") or ""), full, s) for s in specs):
            return i
    return None


def _socket_searcher():
    from . import config as _c  # noqa: F401
    import socket

    def req(obj: dict, timeout: float = 15.0) -> dict | None:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect(str(config.sock_path()))
                s.sendall((json.dumps(obj) + "\n").encode("utf-8"))
                buf = bytearray()
                while b"\n" not in buf:
                    got = s.recv(65536)
                    if not got:
                        break
                    buf += got
            return json.loads(bytes(buf).split(b"\n", 1)[0])
        except (OSError, ValueError):
            return None

    ping = req({"op": "ping"}, 3.0)
    if not (ping and ping.get("ok") and ping.get("embedder") == "ready"):
        return None

    def search(q: str, purpose: str, k: int) -> dict:
        r = req({"op": "search", "q": q, "k": k, "audience": "admin", "purpose": purpose})
        if not r or not r.get("ok"):
            return {"mode": "unavailable", "hits": [], "terms": []}
        return r
    return search


def _direct_searcher(stores: dict, cfg: dict, *, hybrid: bool):
    vindexes = embedder = None
    if hybrid:
        from . import embed as kembed
        from . import vindex as kvindex
        embedder = kembed.FastEmbedder.from_config(cfg, cache_dir=config.home() / "models", role="query",
                                                   local_files_only=True)
        vindexes = {role: kvindex.load(st, embedder.dim, db=role) for role, st in stores.items()}

    def search(q: str, purpose: str, k: int) -> dict:
        return ksearch.search(stores, vindexes, embedder, q, k=k, audience="admin", purpose=purpose,
                              cfg=cfg, deadline_s=10.0)
    return search


def partial_why(res: dict) -> list[str]:
    """Why a search result is partial: its `skipped` reasons (a deadline, a
    store or embedder error) and a service that never answered. "empty query"
    is the question's own property, not a partial search."""
    why = [w for w in str(res.get("skipped") or "").split(", ") if w and w != "empty query"]
    if res.get("mode") == "unavailable":
        why.append("no answer from the service")
    return why


def evaluate(search, cases: list[dict], chunks: _Chunks, cfg: dict) -> dict:
    k_inject = int(config.get(cfg, "inject.purposes.inject-local.k", 4) or 4)
    rec = {"n": 0, "at5": 0, "at10": 0, "missed": []}
    mode_seen = set()
    gate_rows = []          # per case: (kind, should_inject, [(hit, is_relevant)], terms, mode)
    cut: dict[int, list[str]] = {}      # case -> why one of its searches came back partial
    gate_cut: set[int] = set()          # ... where that search was the gate's

    def note(i: int, res: dict, gate: bool) -> None:
        for w in partial_why(res):
            if w not in cut.setdefault(i, []):
                cut[i].append(w)
            if gate:
                gate_cut.add(i)

    for i, c in enumerate(cases, 1):
        kind, q, specs = c.get("kind"), c.get("q") or "", c.get("relevant") or []
        if kind in RECALL_KINDS:
            res = search(q, "tool", 10)
            note(i, res, gate=False)
            mode_seen.add(res.get("mode"))
            r = first_relevant_rank(res.get("hits") or [], specs, chunks)
            rec["n"] += 1
            rec["at5"] += 1 if r is not None and r <= 5 else 0
            rec["at10"] += 1 if r is not None and r <= 10 else 0
            if r is None or r > 10:
                rec["missed"].append(i)
        if kind in ("answerable", "no_answer"):
            ok, _why = ksearch.should_inject(q, cfg)
            res = search(q, "inject-local", k_inject)
            note(i, res, gate=True)
            hits = res.get("hits") or []
            flags = [any(relevant(str(h.get("ref") or ""), chunks.text(h.get("db"), h.get("chunk_id")), s)
                         for s in specs) for h in hits]
            gate_rows.append((i, kind, ok, hits, flags, res.get("terms") or [], res.get("mode") or "keyword"))
    out = {"modes": sorted(m for m in mode_seen if m), "recall": {
        "cases": rec["n"], "at5": round(rec["at5"] / rec["n"], 3) if rec["n"] else None,
        "at10": round(rec["at10"] / rec["n"], 3) if rec["n"] else None, "missed_cases": rec["missed"]},
        "cut_short": [{"case": i, "why": ", ".join(w)} for i, w in sorted(cut.items())]}
    n_ans = sum(1 for r in gate_rows if r[1] == "answerable")
    n_reach = sum(1 for r in gate_rows if r[1] == "answerable" and any(r[4]))
    n_no = sum(1 for r in gate_rows if r[1] == "no_answer")
    table = []
    for t in THRESHOLDS:
        kept = injected = 0
        for (_i, kind, ok, hits, flags, terms, mode) in gate_rows:
            passing = [f for h, f in zip(hits, flags)
                       if ok and ksearch.gate_pass(h, terms, mode=mode, min_cos=t, cfg=cfg)]
            if kind == "answerable" and any(passing):
                kept += 1
            if kind == "no_answer" and passing:
                injected += 1
        table.append({"min_cos": t, "answerable_kept": round(kept / n_ans, 3) if n_ans else None,
                      "reached_kept": round(kept / n_reach, 3) if n_reach else None,
                      "no_answer_injected": round(injected / n_no, 3) if n_no else None})
    ok = [r for r in table
          if r["reached_kept"] is not None and r["no_answer_injected"] is not None
          and r["no_answer_injected"] <= MAX_NO_ANSWER and r["reached_kept"] >= MIN_KEPT]
    best = None
    if ok:
        # Both counts only fall as min_cos rises, so the tied thresholds are
        # one run; its middle is the furthest from where either count changes.
        most = max(r["reached_kept"] for r in ok)
        ok = [r for r in ok if r["reached_kept"] == most]
        fewest = min(r["no_answer_injected"] for r in ok)
        tied = [r["min_cos"] for r in ok if r["no_answer_injected"] == fewest]
        best = tied[(len(tied) - 1) // 2]
    withheld = None
    if gate_cut:
        # The table is still reported; a threshold read off partial hits is not chosen.
        withheld = (f"{len(gate_cut)} of the gate's searches came back partial "
                    f"(cases {sorted(gate_cut)})")
        best = None
    out["gate"] = {"answerable": n_ans, "reached": n_reach, "no_answer": n_no, "table": table,
                   "chosen_min_cos": best, "withheld": withheld}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="retro_knowledge.py eval")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--keyword", action="store_true", help="evaluate keyword mode only")
    a = ap.parse_args(argv)
    cfg = config.load_config()
    cases = load_cases(cfg, a.private)
    from .store import Store
    stores = {role: Store(config.db_path(role), role=role, readonly=True, timeout=5.0)
              for role in ("memory", "index") if config.db_path(role).is_file()}
    if not stores:
        print("no knowledge database to evaluate", file=sys.stderr)
        return 1
    chunks = _Chunks(stores)
    report = {"cases": len(cases), "private": a.private, "runs": {}}
    runs = []
    if not a.keyword:
        s = _socket_searcher()
        if s is not None:
            runs.append(("service", s))
        else:
            try:
                runs.append(("hybrid-direct", _direct_searcher(stores, cfg, hybrid=True)))
            except Exception as e:  # noqa: BLE001 - no fastembed here: keyword only
                report["hybrid_unavailable"] = type(e).__name__
    runs.append(("keyword", _direct_searcher(stores, cfg, hybrid=False)))
    for name, s in runs:
        report["runs"][name] = evaluate(s, cases, chunks, cfg)
    primary = report["runs"][runs[0][0]]
    hybrid_run = runs[0][0] != "keyword"
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"eval: {len(cases)} case(s){' incl. private' if a.private else ''}")
        for name, r in report["runs"].items():
            rc = r["recall"]
            print(f"  [{name}] modes {r['modes']}: recall@5 {rc['at5']}  recall@10 {rc['at10']} "
                  f"over {rc['cases']} (missed cases {rc['missed_cases']})")
            cs = r["cut_short"]
            if cs:
                shown = "; ".join(f"{c['case']}: {c['why']}" for c in cs[:8]) + (" ..." if len(cs) > 8 else "")
                print(f"  [{name}] WARNING: {len(cs)} case(s) had a search come back PARTIAL ({shown}) - "
                      "they count as whatever the partial hits say, so this run measures the "
                      "service's load as much as its ranking; re-run it when the service is idle")
        g = primary["gate"]
        print(f"  gate ({runs[0][0]}): {g['answerable']} answerable ({g['reached']} reached by the search) / "
              f"{g['no_answer']} no_answer cases")
        for row in g["table"] if hybrid_run else g["table"][:1]:
            print(f"    min_cos {row['min_cos']:.2f}: answerable kept {row['answerable_kept']} "
                  f"(of those reached {row['reached_kept']}), no_answer injected {row['no_answer_injected']}")
        if g["chosen_min_cos"] is not None:
            print(f"  chosen min_cos: {g['chosen_min_cos']}")
        elif g.get("withheld"):
            print(f"  NO threshold chosen: {g['withheld']} - re-run it when the service is idle")
        else:
            print("  NO threshold meets <= 10 % no_answer injected and >= 85 % of the reached cases kept")
    return 0 if primary["gate"]["chosen_min_cos"] is not None else 1


if __name__ == "__main__":
    sys.exit(main())
