"""knowledge/embed.py: the embedder interface (scripts/knowledge/DESIGN.md §6.4,
§12.5). The suite runs under the system python, which has no fastembed: the
production FastEmbedder test skips there, and everything else is exercised
through the deterministic test-only HashEmbedder."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import embed as ke  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


def test_importing_embed_loads_neither_numpy_nor_fastembed():
    code = ("import sys; sys.path.insert(0, %r); import knowledge.embed, knowledge.store, knowledge.search, "
            "knowledge.ctx; print(sorted(m for m in ('numpy', 'fastembed', 'onnxruntime') if m in sys.modules))"
            % SCRIPTS)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip() == "[]"


def test_hash_embedder_is_deterministic_normalized_and_topical():
    np = pytest.importorskip("numpy")
    e = ke.HashEmbedder()
    assert e.dim == 64 and e.name and not ke.is_production(e) and ke.is_usable(e)
    docs = ["the voodoo card renders quake through glide",
            "bake bread with flour water and yeast",
            ""]
    a = e.embed(docs)
    b = ke.HashEmbedder().embed(docs)
    assert a.shape == (3, 64) and a.dtype == np.float32
    assert np.array_equal(a, b)
    assert np.allclose(np.linalg.norm(a[:2], axis=1), 1.0)
    assert np.linalg.norm(a[2]) == 0.0                 # empty text: zero vector, not NaN
    q = e.query("which glide card renders quake")
    assert q.shape == (64,)
    assert float(a[0] @ q) > float(a[1] @ q)
    assert e.embed([]).shape == (0, 64)


def test_query_instruction_is_prepended_and_query_is_clipped():
    np = pytest.importorskip("numpy")
    e = ke.HashEmbedder(query_instruction="represent this sentence for searching: ", query_chars=20)
    plain = ke.HashEmbedder(query_chars=20)
    assert not np.allclose(e.query("glide quake voodoo"), plain.query("glide quake voodoo"))
    assert np.allclose(e.query("x" * 20 + " later words"), e.query("x" * 20))


def test_count_truncated_estimates_tokens():
    e = ke.HashEmbedder()
    assert e.count_truncated(["short", "word " * 600, "a" * 3000, ""]) == 2
    assert ke.approx_tokens("") == 2
    assert ke.approx_tokens("abcdefgh 12 !") == 2 + 2 + 1 + 1
    assert ke.approx_tokens("word " * 600) > 512


def test_null_embedder_is_keyword_mode():
    n = ke.NullEmbedder()
    assert not ke.is_usable(n) and not ke.is_usable(None) and not ke.is_production(n)
    with pytest.raises(RuntimeError):
        n.embed(["x"])
    with pytest.raises(RuntimeError):
        n.query("x")
    assert n.count_truncated(["x"]) == 0


def test_probe_text_and_identity():
    assert len(ke.PROBE_TEXT) > 40 and ke.PROBE_TEXT.isascii()
    ident = ke.identity(ke.HashEmbedder(query_instruction="q: "))
    assert ident == {"embed_model": "hash-test", "embed_dim": "64", "embed_ver": "test", "ort_ver": "none",
                     "query_instruction": "q: "}


def test_fast_embedder_needs_fastembed_and_its_model():
    pytest.importorskip("fastembed")
    np = pytest.importorskip("numpy")
    cache = os.path.expanduser("~/.retro-fleet/knowledge/models")
    if not os.path.isdir(cache):
        pytest.skip("no local model cache")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    e = ke.FastEmbedder("BAAI/bge-small-en-v1.5", cache_dir=cache, threads=2,
                        query_instruction="Represent this sentence for searching relevant passages: ",
                        local_files_only=True)
    assert e.dim == 384 and ke.is_production(e)
    d = e.embed(["The Voodoo 5 renders Quake III through Glide.", "A recipe for banana bread."])
    assert np.allclose(np.linalg.norm(d, axis=1), 1.0, atol=1e-5)
    q = e.query("which card runs Quake 3 with Glide?")
    assert float(d[0] @ q) > float(d[1] @ q)
    assert not np.allclose(q, e.embed(["which card runs Quake 3 with Glide?"])[0])
    assert e.count_truncated(["short", "word " * 900]) == 1
