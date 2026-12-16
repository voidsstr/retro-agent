"""Embedders for the shared knowledge store (DESIGN.md §6.4, §12.5).

FastEmbedder is the production one: fastembed's quantized ONNX
bge-small-en-v1.5 (384-d) on the CPU. fastembed and numpy are imported
INSIDE its constructor, so importing this module costs nothing - the brain
and the system-python test suite import it without either package.

HashEmbedder is a deterministic stand-in for tests (feature hashing, 64-d):
related texts share words and therefore score above unrelated ones, which is
all a retrieval test needs. NullEmbedder marks keyword-only operation. The
service refuses both outside tests (is_production), because their vectors
must never reach a real database's vecs table or embedder identity.
"""
from __future__ import annotations

import hashlib
import re
import threading

# Never change this sentence: meta.probe holds its vector, and a mismatch
# (cosine below embed.probe_min_cos) re-embeds every chunk.
PROBE_TEXT = ("The retro fleet's Voodoo 5 6000 box renders Quake III through our own Glide "
              "driver; GAMESYNC stages every title from the share.")

DEFAULT_MAX_TOKENS = 512
# Without the model's tokenizer, count_truncated estimates WordPiece tokens:
# BERT's tokenizer emits one token per punctuation mark or symbol, roughly one
# per 4 letters of a word (long words split into pieces) and one per 2 digits.
_APPROX_RE = re.compile(r"[A-Za-z]+|\d+|[^\sA-Za-z\d]")
_WORD_RE = re.compile(r"[a-z0-9]+")


def approx_tokens(text: str) -> int:
    """A deliberately generous WordPiece token estimate (plus [CLS]/[SEP])."""
    n = 2
    for m in _APPROX_RE.finditer(text or ""):
        s = m.group(0)
        if s[0].isalpha():
            n += max(1, (len(s) + 3) // 4)
        elif s[0].isdigit():
            n += max(1, (len(s) + 1) // 2)
        else:
            n += 1
    return n


def _l2_rows(arr):
    import numpy as np
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (arr / norms).astype(np.float32, copy=False)


class FastEmbedder:
    """fastembed TextEmbedding behind the embedder interface. Documents are
    embedded as given (callers pass heading + "\\n" + text, unprefixed);
    query() prepends the query instruction to the first query_chars chars."""

    def __init__(self, model: str, *, cache_dir, threads: int | None, query_instruction: str,
                 query_chars: int = 2000, max_tokens: int = DEFAULT_MAX_TOKENS,
                 batch_size: int = 32, local_files_only: bool | None = None):
        import numpy as np            # noqa: F401  (fail here, not mid-embed)
        import fastembed
        from fastembed import TextEmbedding
        try:
            import onnxruntime
            ort_version = str(onnxruntime.__version__)
        except Exception:  # noqa: BLE001 - the version string is informational
            ort_version = "unknown"
        kwargs = {}
        if local_files_only is not None:
            kwargs["local_files_only"] = bool(local_files_only)
        # The CPU provider, named: the host's GPU belongs to its own inference
        # engine and comes and goes (docs/host-issues-log.md).
        self._te = TextEmbedding(model_name=model, cache_dir=str(cache_dir), threads=threads,
                                 providers=["CPUExecutionProvider"], **kwargs)
        self.name = str(model)
        self.dim = int(self._te.embedding_size)
        self.version = str(getattr(fastembed, "__version__", "unknown"))
        self.ort_version = ort_version
        self.query_instruction = query_instruction or ""
        self.query_chars = int(query_chars)
        self.max_tokens = int(max_tokens)
        self.batch_size = max(1, int(batch_size))
        self._lock = threading.Lock()

    @classmethod
    def from_config(cls, cfg: dict, *, cache_dir, role: str = "bulk", **kw) -> "FastEmbedder":
        """The embedder the service builds: role 'bulk' (the embed worker) or
        'query' (socket searches), threads from embed.<role>_threads."""
        e = (cfg or {}).get("embed", {}) or {}
        threads = e.get("query_threads" if role == "query" else "bulk_threads")
        return cls(e.get("model", "BAAI/bge-small-en-v1.5"), cache_dir=cache_dir,
                   threads=None if threads is None else int(threads),
                   query_instruction=e.get("query_instruction", ""),
                   query_chars=int(e.get("query_chars", 2000)),
                   batch_size=int(e.get("batch", 32)), **kw)

    def embed(self, texts: list[str]):
        """(n, dim) float32, every row L2-normalized."""
        import numpy as np
        texts = ["" if t is None else str(t) for t in texts]
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        with self._lock:
            rows = list(self._te.embed(texts, batch_size=self.batch_size))
        arr = np.asarray(rows, dtype=np.float32).reshape(len(texts), self.dim)
        return _l2_rows(arr)

    def query(self, text: str):
        """(dim,) - the query instruction + the first query_chars chars."""
        return self.embed([self.query_instruction + ("" if text is None else str(text))[:self.query_chars]])[0]

    def _tokenizer(self):
        inner = getattr(self._te, "model", None)
        tok = getattr(inner, "tokenizer", None)
        if tok is None and hasattr(inner, "_ensure_tokenizer"):
            try:
                inner._ensure_tokenizer()
                tok = getattr(inner, "tokenizer", None)
            except Exception:  # noqa: BLE001 - fall back to the estimate
                tok = None
        return tok

    def count_truncated(self, texts) -> int:
        """How many texts the model cuts at max_tokens. Exact through the
        model's own tokenizer (truncation reports the overflow); when that is
        unreachable, approx_tokens() estimates it."""
        texts = ["" if t is None else str(t) for t in texts]
        if not texts:
            return 0
        tok = self._tokenizer()
        if tok is not None:
            try:
                with self._lock:
                    encs = tok.encode_batch(texts)
                return sum(1 for e in encs if getattr(e, "overflowing", None))
            except Exception:  # noqa: BLE001 - fall back to the estimate
                pass
        return sum(1 for t in texts if approx_tokens(t) > self.max_tokens)


class HashEmbedder:
    """Deterministic feature-hashing embedder for TESTS (dim 64): words
    (lower-cased, a plural 's' folded) hashed with blake2b into signed
    buckets, L2-normalized. Same interface as FastEmbedder."""

    name = "hash-test"
    version = "test"
    ort_version = "none"

    def __init__(self, dim: int = 64, *, query_instruction: str = "", query_chars: int = 2000,
                 max_tokens: int = DEFAULT_MAX_TOKENS):
        self.dim = int(dim)
        self.query_instruction = query_instruction
        self.query_chars = int(query_chars)
        self.max_tokens = int(max_tokens)

    @staticmethod
    def _words(text: str) -> list[str]:
        out = []
        for w in _WORD_RE.findall((text or "").lower()):
            if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
                w = w[:-1]
            out.append(w)
        return out

    def embed(self, texts: list[str]):
        import numpy as np
        texts = ["" if t is None else str(t) for t in texts]
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in self._words(t):
                h = hashlib.blake2b(w.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(h[:4], "little") % self.dim
                out[i, idx] += 1.0 if h[4] & 1 else -1.0
        return _l2_rows(out)

    def query(self, text: str):
        return self.embed([self.query_instruction + ("" if text is None else str(text))[:self.query_chars]])[0]

    def count_truncated(self, texts) -> int:
        return sum(1 for t in texts if approx_tokens("" if t is None else str(t)) > self.max_tokens)


class NullEmbedder:
    """Keyword-only marker: search() runs FTS alone when handed one."""

    name = "none"
    dim = 0
    version = ""
    ort_version = ""

    def embed(self, texts):
        raise RuntimeError("keyword-only: no embedder is loaded")

    def query(self, text):
        raise RuntimeError("keyword-only: no embedder is loaded")

    def count_truncated(self, texts) -> int:
        return 0


def is_production(e) -> bool:
    """Only a FastEmbedder may write vectors or embedder identity outside tests."""
    return isinstance(e, FastEmbedder)


def is_usable(e) -> bool:
    """Can this embedder produce query vectors (False for None/NullEmbedder)?"""
    return e is not None and not isinstance(e, NullEmbedder) and int(getattr(e, "dim", 0) or 0) > 0


def identity(e) -> dict:
    """The embedder identity recorded in meta (DESIGN.md §6.4), minus the
    probe vector, which the service computes from PROBE_TEXT."""
    return {"embed_model": str(getattr(e, "name", "")), "embed_dim": str(int(getattr(e, "dim", 0) or 0)),
            "embed_ver": str(getattr(e, "version", "")), "ort_ver": str(getattr(e, "ort_version", "")),
            "query_instruction": str(getattr(e, "query_instruction", ""))}
