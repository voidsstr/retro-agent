"""knowledge/vindex.py: the in-memory vector index (scripts/knowledge/DESIGN.md
§6.5) - capacity growth, masked removal and compaction, snapshot isolation,
and every search filter applied before the top-k cut."""
from __future__ import annotations

import os
import sys
import threading

import pytest

np = pytest.importorskip("numpy")

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import vindex as kv  # noqa: E402

DIM = 8


def unit(i, dim=DIM):
    v = np.zeros(dim, dtype=np.float32)
    v[i % dim] = 1.0
    return v


def near(i, j, w=0.5, dim=DIM):
    """Mostly axis i, a little of axis j."""
    v = unit(i, dim) + w * unit(j, dim)
    return v / np.linalg.norm(v)


def attrs(**kw):
    base = {"source": "repo", "visibility": "all", "key": None, "ts": None, "trusted": 1, "inject": 1,
            "part": "body", "wclass": "repo-md"}
    base.update(kw)
    return base


def test_add_len_cos_and_replace():
    vi = kv.VIndex(DIM, "index")
    vi.add([(1, unit(0), attrs()), (2, unit(1), attrs()), (3, near(0, 1), attrs())])
    assert len(vi) == 3 and 2 in vi and 9 not in vi
    snap = vi.snapshot()
    assert snap.topk(unit(0), 2) == [(1, pytest.approx(1.0)), (3, pytest.approx(float(near(0, 1)[0])))]
    assert snap.cos(2, unit(1)) == pytest.approx(1.0)
    assert snap.cos(99, unit(1)) is None
    # vectors are normalized on the way in; a blob works too
    vi.add([(4, 3.0 * unit(2), attrs()), (5, kv.to_blob(unit(3)), attrs())])
    assert vi.snapshot().cos(4, unit(2)) == pytest.approx(1.0)
    assert vi.snapshot().cos(5, unit(3)) == pytest.approx(1.0)
    # re-adding an id replaces it
    vi.add([(1, unit(5), attrs())])
    assert len(vi) == 5
    s2 = vi.snapshot()
    assert s2.cos(1, unit(5)) == pytest.approx(1.0) and s2.cos(1, unit(0)) == pytest.approx(0.0)
    assert [c for c, _ in s2.topk(unit(0), 5)][0] == 3
    with pytest.raises(ValueError):
        vi.add([(9, np.ones(DIM + 1), attrs())])
    with pytest.raises(ValueError):
        kv.VIndex(0, "index")


def test_capacity_doubles_without_losing_rows():
    vi = kv.VIndex(DIM, "index", capacity=64)
    for start in range(0, 300, 7):
        vi.add([(i, unit(i), attrs()) for i in range(start, min(start + 7, 300))])
    assert len(vi) == 300 and vi.capacity >= 300 and vi.capacity % 64 == 0
    snap = vi.snapshot()
    assert snap.cos(299, unit(299)) == pytest.approx(1.0)
    assert sorted(vi.ids()) == list(range(300))


def test_remove_masks_and_compacts_over_a_quarter_dead():
    vi = kv.VIndex(DIM, "index")
    vi.add([(i, unit(i), attrs()) for i in range(100)])
    vi.remove(range(0, 20))                       # 20 % dead: masked only
    assert len(vi) == 80 and vi.rows_used == 100
    assert all(cid >= 20 for cid, _ in vi.snapshot().topk(unit(0), 50))
    vi.remove(range(20, 30))                      # 30 % dead: compacted
    assert len(vi) == 70 and vi.rows_used == 70
    vi.remove([12345, 20])                        # unknown / already removed ids are ignored
    assert len(vi) == 70
    assert sorted(vi.ids()) == list(range(30, 100))
    snap = vi.snapshot()
    assert snap.cos(31, unit(31)) == pytest.approx(1.0) and snap.cos(5, unit(5)) is None


def test_snapshot_is_isolated_from_later_changes():
    vi = kv.VIndex(DIM, "index", capacity=64)
    vi.add([(i, unit(i), attrs()) for i in range(40)])
    old = vi.snapshot()
    vi.remove(range(0, 8))                         # mask (copy-on-write of the alive array)
    vi.set_attrs([9], {"visibility": "admin"})     # attribute change
    vi.add([(i, unit(i), attrs()) for i in range(40, 200)])   # growth: new arrays
    vi.remove(range(40, 120))                      # compaction: new arrays again
    assert len(old) == 40
    assert old.cos(3, unit(3)) == pytest.approx(1.0)
    assert 9 in [c for c, _ in old.topk(unit(9), 3)]
    assert old.cos(150, unit(150)) is None
    new = vi.snapshot()
    assert new.cos(3, unit(3)) is None and new.cos(150, unit(150)) == pytest.approx(1.0)
    assert 9 not in [c for c, _ in new.topk(unit(9), 3)]
    assert 9 in [c for c, _ in new.topk(unit(9), 3, audience="admin")]


def test_visibility_filter_before_the_cut():
    vi = kv.VIndex(DIM, "memory")
    vi.add([(1, unit(0), attrs(source="note", visibility="key", key="web-42")),
            (2, unit(0), attrs(source="note", visibility="admin", key="web-17")),
            (3, near(0, 1, 0.9), attrs(source="note", visibility="all", key="192.168.1.110")),
            (4, unit(1), attrs(source="note", visibility="bogus"))])
    s = vi.snapshot()
    # k=1: the two better rows are invisible, so the visible one must still come back
    assert [c for c, _ in s.topk(unit(0), 1)] == [3]
    assert [c for c, _ in s.topk(unit(0), 1, audience="admin")] == [2]
    assert [c for c, _ in s.topk(unit(0), 1, caller_key="web-42")] == [1]
    assert sorted(c for c, _ in s.topk(unit(0), 9, audience="admin", caller_key="web-42")) == [1, 2, 3]
    assert [c for c, _ in s.topk(unit(0), 9, caller_key="web-43")] == [3]
    assert 4 not in [c for c, _ in s.topk(unit(1), 9, audience="admin", caller_key="x")]   # unknown = nobody
    assert s.topk(unit(0), 0) == [] and kv.VIndex(DIM, "x").snapshot().topk(unit(0), 3) == []


def test_source_inject_part_and_id_filters():
    vi = kv.VIndex(DIM, "index")
    vi.add([(1, unit(0), attrs(source="repo")),
            (2, near(0, 1, 0.1), attrs(source="fleet", inject=0)),
            (3, near(0, 1, 0.2), attrs(source="repo", part="tool")),
            (4, near(0, 1, 0.3), attrs(source="host"))])
    s = vi.snapshot()
    ids = lambda **kw: [c for c, _ in s.topk(unit(0), 9, **kw)]  # noqa: E731
    assert ids() == [1, 2, 3, 4]
    assert ids(sources=["fleet", "host"]) == [2, 4]
    assert ids(sources=["nothing-like-this"]) == []
    assert ids(inject_only=True) == [1, 3, 4]
    assert ids(parts=("body",)) == [1, 2, 4]
    assert ids(parts=("tool",)) == [3]
    assert ids(exclude_chunk_ids=(1, 4)) == [2, 3]


def test_exclude_key_since_only_drops_chat_derived_rows():
    vi = kv.VIndex(DIM, "memory")
    k = "192.168.1.110"
    vi.add([(1, unit(0), attrs(source="chat", key=k, ts=100.0)),
            (2, near(0, 1, 0.1), attrs(source="chat", key=k, ts=300.0)),
            (3, near(0, 1, 0.2), attrs(source="note", key=k, ts=None)),
            (4, near(0, 1, 0.3), attrs(source="digest", key=k, ts=250.0)),
            (5, near(0, 1, 0.4), attrs(source="chat", key="web-1", ts=900.0)),
            (6, near(0, 1, 0.5), attrs(source="fleet", key=k, ts=999.0))])
    s = vi.snapshot()
    ids = lambda **kw: [c for c, _ in s.topk(unit(0), 9, **kw)]  # noqa: E731
    assert ids(exclude_key=k, exclude_since=200.0) == [1, 5, 6]
    assert ids(exclude_key=k, exclude_since=None) == [5, 6]
    assert ids(exclude_key="never-seen", exclude_since=0.0) == [1, 2, 3, 4, 5, 6]


def test_set_attrs_updates_only_given_fields():
    vi = kv.VIndex(DIM, "memory")
    vi.add([(1, unit(0), attrs(source="chat", key="web-1", ts=5.0))])
    vi.set_attrs([1, 77], {"visibility": "key"})
    s = vi.snapshot()
    assert s.topk(unit(0), 3) == []
    assert [c for c, _ in s.topk(unit(0), 3, caller_key="web-1")] == [1]
    assert [c for c, _ in s.topk(unit(0), 3, caller_key="web-1", exclude_key="web-1",
                                  exclude_since=1.0)] == []


def test_ties_are_deterministic_and_nonfinite_rows_never_win():
    vi = kv.VIndex(DIM, "index")
    vi.add([(5, unit(0), attrs()), (2, unit(0), attrs()), (9, unit(0), attrs())])
    assert [c for c, _ in vi.snapshot().topk(unit(0), 3)] == [2, 5, 9]
    assert [c for c, _ in vi.snapshot().topk(unit(0), 2)] == [2, 5]
    bad = kv.VIndex(DIM, "index")
    v = unit(0).copy()
    v[1] = np.nan
    bad.add([(1, v, attrs()), (2, unit(0), attrs())])
    assert [c for c, _ in bad.snapshot().topk(unit(0), 2)] == [2]


def test_concurrent_writers_and_snapshot_readers():
    vi = kv.VIndex(DIM, "index", capacity=64)
    errors = []
    done = threading.Event()

    def writer(base):
        try:
            for i in range(200):
                cid = base + i
                vi.add([(cid, unit(cid), attrs())])
                if i % 3 == 0:
                    vi.remove([cid])
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    def reader():
        try:
            while not done.is_set():
                s = vi.snapshot()
                for cid, score in s.topk(unit(1), 10):
                    assert np.isfinite(score)
                assert len(s) >= 0
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ws = [threading.Thread(target=writer, args=(b,)) for b in (0, 10000, 20000)]
    rs = [threading.Thread(target=reader) for _ in range(2)]
    for t in rs + ws:
        t.start()
    for t in ws:
        t.join(60)
    done.set()
    for t in rs:
        t.join(60)
    assert errors == []
    expected = {b + i for b in (0, 10000, 20000) for i in range(200) if i % 3}
    assert set(vi.ids()) == expected and len(vi) == len(expected)


def test_load_from_a_store_like_source():
    rows = [(1, kv.to_blob(unit(0)), attrs()), (2, kv.to_blob(unit(1)), attrs()),
            (3, kv.to_blob(np.ones(DIM + 2)), attrs())]

    class FakeStore:
        def vector_rows(self):
            return iter(rows)

    vi = kv.load(FakeStore(), DIM, db="index")
    assert len(vi) == 2 and vi.load_skipped == 1 and vi.db == "index"
