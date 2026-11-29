"""hfmirror's space accounting through the REAL pipeline - downloader, uploader and verifier
threads, the drain barrier and both retry passes - against a fake NAS.

Why a pipeline test: the 2026-11-28 fix moved WHERE a file's reservation is released (when
its put returns, not after read-back, which had counted every big file twice). A unit test of
reserve()/release() arithmetic cannot see a moved release. Each file has a distinct size, so
every release is matched to the reserve it undoes and a leak or a double release shows up by
name. Adapted from the code review's harness. The last test pins the bug that review found:
a re-put after a failed read-back wrote bytes no reservation covered, so a put that said OK and
landed nothing, plus other NAS writers, could take the share below its floor silently.
"""
import collections
import importlib.util
import os
import tempfile
import threading
import types
import time as _time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "scripts", "models", "hfmirror.py")
CAP = 10 ** 6


@pytest.fixture
def hm(monkeypatch):
    spec = importlib.util.spec_from_file_location("hfmirror_pipeline_under_test", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.sharewrite, "put", lambda *a, **k: 0)   # SHA256SUMS/SOURCE/README
    mod.time = types.SimpleNamespace(time=_time.time, sleep=lambda s: None)
    return mod


def F(name, size):
    return {"name": name, "size": size, "sha256": "x" * 64}


def first_n(n, then, before):
    return lambda k: before if k <= n else then


def build(hm, files, behaviour, floor, room, preshare=(), on_put=None):
    tmp = tempfile.mkdtemp()
    sharedir = os.path.join(tmp, "share")
    for k, v in dict(STATE_DIR=tmp, LOG=os.path.join(tmp, "hfmirror.log"),
                     STATE=os.path.join(tmp, "state.json"), STATUS=os.path.join(tmp, "status.json"),
                     STAGING=os.path.join(tmp, "staging"), NAS_FLOOR=floor).items():
        setattr(hm, k, v)
    share = {}                                   # dest -> (size, good)
    foreign = {"bytes": 0}                       # other writers on the same NAS
    lowest = {"free": None}
    lock = threading.Lock()

    def free_now():
        return CAP - (CAP - floor - room) - sum(s for s, _ in share.values()) - foreign["bytes"]

    def note_free():
        f = free_now()
        lowest["free"] = f if lowest["free"] is None else min(lowest["free"], f)

    def put_share(dest, size, good):
        with lock:
            share[dest] = (size, good)
        p = hm.mnt_path(dest)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.truncate(size)
        note_free()

    def del_share(dest):
        with lock:
            share.pop(dest, None)
        try:
            os.unlink(hm.mnt_path(dest))
        except OSError:
            pass

    hm.mnt_path = lambda rel: os.path.join(sharedir, *rel.split("/"))
    hm.nas_free = free_now
    hm.local_free = lambda: 10 ** 15
    hm.load_queue = lambda: {"items": [{"repo": "o/r"}]}
    for name, good in preshare:
        f = next(f for f in files if f["name"] == name)
        put_share(hm.dest_path("o/r", name), f["size"], good)
    counts = collections.Counter()

    class FakeNas:
        auth = None

        def put(self, local, dest):
            name = dest.split("/")[-1]
            counts["put:" + name] += 1
            f = next(f for f in files if f["name"] == name)
            how = behaviour.get(("put", name), lambda n: "land")(counts["put:" + name])
            if on_put:
                on_put(name, counts["put:" + name], foreign)
            if how == "fail":
                return False, "NT_STATUS_IO_TIMEOUT"
            if how == "diskfull":
                return False, "NT_STATUS_DISK_FULL"
            if how == "drop":                    # says OK, lands nothing
                return True, "putting file"
            put_share(dest, f["size"], how != "corrupt")
            return True, "putting file"

        def delete(self, dest):
            counts["delete:" + dest.split("/")[-1]] += 1
            del_share(dest)

    def fake_verify(f, dest, progress=None, wait_s=60):
        got = share.get(dest)
        if got is None:
            return False, "absent on the share"
        return (got[0] == f["size"] and got[1]), ("x" * 64 if got[1] else "bad hash")

    hm.Nas.verify = staticmethod(fake_verify)
    r = hm.Runner(hm.Store(), FakeNas())

    def prepare(it):
        st = r.store.item(it["repo"])
        with r.store.lock:
            st.update({"sha": "s" * 40, "license": None, "license_name": None,
                       "total_bytes": sum(f["size"] for f in files), "file_count": len(files)})
        r.items[it["repo"]] = {"meta": {"sha": "s" * 40, "last_modified": None}, "files": files}
        return True
    r.prepare = prepare

    def download(repo, sha, f):
        counts["dl:" + f["name"]] += 1
        how = behaviour.get(("dl", f["name"]), lambda n: "ok")(counts["dl:" + f["name"]])
        if how == "fail":
            raise IOError("simulated download failure")
        if how == "stop":
            r.halt("simulated halt mid-download")
            return None
        p = r.staging_path(repo, f["name"])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").close()
        return p
    r.download = download

    outstanding, problems = collections.Counter(), []
    real_reserve, real_release = r.reserve, r.release

    def reserve(size):
        outstanding[size] += 1
        real_reserve(size)

    def release(size):
        if outstanding[size] <= 0:
            problems.append("release of %d with no reservation outstanding" % size)
        outstanding[size] -= 1
        real_release(size)
        if r.inflight < 0:
            problems.append("inflight went negative: %d" % r.inflight)
    r.reserve, r.release = reserve, release
    return types.SimpleNamespace(r=r, counts=counts, outstanding=outstanding, problems=problems,
                                 share=share, lowest=lowest, floor=floor)


def run(h):
    h.r.run()
    leaks = {k: v for k, v in h.outstanding.items() if v}
    return h.r.store.item("o/r"), leaks


def test_every_path_balances_its_reservations(hm):
    files = [F("n1", 11), F("d2", 12), F("p3", 13), F("v4", 14), F("s5", 15), F("s6", 16), F("x7", 17)]
    beh = {
        ("dl", "d2"): first_n(3, "ok", "fail"),            # all 3 tries fail in pass 1
        ("put", "p3"): first_n(3, "land", "fail"),         # all 3 puts fail in pass 1
        ("put", "v4"): first_n(1, "land", "drop"),         # put says OK, nothing lands; re-put lands
        ("put", "x7"): first_n(3, "land", "corrupt"),      # put + 2 re-puts corrupt in pass 1
    }
    h = build(hm, files, beh, floor=1000, room=10 ** 5, preshare=[("s5", True), ("s6", False)])
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert {"n1", "v4", "s5"} <= set(st["files"])          # these land in the first pass
    assert set(st["files"]) == {f["name"] for f in files}  # the retry passes finish the rest
    assert h.r.stop_reason is None


def test_a_halt_mid_download_leaves_nothing_reserved(hm):
    files = [F("a1", 21), F("a2", 22), F("a3", 23)]
    h = build(hm, files, {("dl", "a2"): lambda k: "stop"}, floor=1000, room=10 ** 5)
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert "simulated halt" in h.r.stop_reason


def test_the_floor_refuses_a_file_that_would_cross_it(hm):
    files = [F("b1", 31), F("b2", 32), F("b3", 300)]
    h = build(hm, files, {}, floor=1000, room=100)
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert "floor" in h.r.stop_reason
    assert "b3" not in st["files"] and h.counts["dl:b3"] == 0
    assert h.lowest["free"] >= h.floor


def test_disk_full_stops_the_run_and_releases(hm):
    files = [F("c1", 41), F("c2", 42), F("c3", 43)]
    h = build(hm, files, {("put", "c2"): lambda k: "diskfull"}, floor=1000, room=10 ** 5)
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert "DISK FULL" in h.r.stop_reason


def test_a_reput_after_a_lost_write_never_crosses_the_floor(hm):
    # 70 bytes of room. The 60-byte file's first put says OK and lands NOTHING, so the
    # share does not count it; while it waits for read-back another NAS writer takes 30.
    # The re-put must see that only 40 is left and refuse - before the fix it wrote 60
    # unreserved bytes and left the share 20 below the floor, with nothing saying so.
    files = [F("big", 60)]

    def other_writer(name, n, foreign):
        if name == "big" and n == 1:
            foreign["bytes"] += 30

    h = build(hm, files, {("put", "big"): first_n(1, "land", "drop")}, floor=1000, room=70,
              on_put=other_writer)
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert h.lowest["free"] is None or h.lowest["free"] >= h.floor
    assert h.counts["put:big"] == 1                     # the unsafe re-put never happened
    assert "floor" in (h.r.stop_reason or "")
    assert "big" in st["failed"] and "big" not in st["files"]


def test_a_resumed_run_leaves_no_staging_copy_behind(hm):
    # A run stopped between a file's put and its read-back leaves the staging copy. The
    # next run proves the share copy with NO local file, and before the fix never removed
    # the staged one: three shards, 39 GB, sat in staging for days after two restarts
    # (found 2026-11-28). r1 = on the share at full size but never recorded; r2 = recorded
    # verified by an earlier run, with its staged copy and a half download left; r3 = an
    # ordinary file this run downloads, which must still be cleaned up as before.
    files = [F("r1", 51), F("r2", 52), F("r3", 53)]
    h = build(hm, files, {}, floor=1000, room=10 ** 5, preshare=[("r1", True), ("r2", True)])
    h.r.store.mark("o/r", "r2", "x" * 64, 52)
    stale = [h.r.staging_path("o/r", "r1"), h.r.staging_path("o/r", "r2"),
             h.r.staging_path("o/r", "r2") + ".part"]
    for p, n in zip(stale, (51, 52, 7)):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b"\0" * n)
    st, leaks = run(h)
    assert not h.problems and not leaks and h.r.inflight == 0
    assert set(st["files"]) == {"r1", "r2", "r3"} and h.r.stop_reason is None
    assert [p for p in stale if os.path.exists(p)] == []       # the fix
    assert not os.path.exists(h.r.staging_path("o/r", "r3"))   # the ordinary path, unchanged
    # proven where they lie, never fetched or written again
    assert h.counts["dl:r1"] == h.counts["dl:r2"] == 0
    assert h.counts["put:r1"] == h.counts["put:r2"] == 0
