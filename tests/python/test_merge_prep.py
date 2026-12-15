"""scripts/dosgames/merge_prep.py - folds helper-prepared DOS titles into the
win9x-dos spec (2026-12-15, the ranked DOS queue for .243).

It must: append only STATUS=OK titles whose tree and icon exist; never
reorder or rewrite an entry already in the spec (the spec was once re-sorted
wholesale by a careless insert); and say why a title was not merged.
"""
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "merge_prep", os.path.join(HERE, "..", "..", "scripts", "dosgames", "merge_prep.py"))
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)


def prep(root, lib, status="OK", lib_in_spec=None, tree=True):
    d = root / lib
    (d / "tree").mkdir(parents=True)
    (d / "X.ICO").write_bytes(b"\0")
    (d / "STATUS.txt").write_text(status + "\n")
    e = {"lib": lib_in_spec or lib, "title": lib,
         "tree": str(d / "tree") if tree else str(d / "nope"), "icon": str(d / "X.ICO")}
    (d / "spec.json").write_text(json.dumps(e))


def test_merges_ok_titles_and_never_touches_existing(tmp_path):
    root = tmp_path / "prep"
    sp = tmp_path / "spec.json"
    existing = [{"lib": "DOS-Zed", "title": "Z"}, {"lib": "DOS-Abe", "title": "A"}]
    sp.write_text(json.dumps(existing, indent=1))
    prep(root, "DOS-Good")
    prep(root, "DOS-Skip", status="SKIP: copy protection")
    prep(root, "DOS-Wrong", lib_in_spec="DOS-Other")
    prep(root, "DOS-NoTree", tree=False)
    prep(root, "DOS-Zed")
    msgs = []
    added = mp.merge(["DOS-Good", "DOS-Skip", "DOS-Wrong", "DOS-NoTree", "DOS-Zed"],
                     spec_path=str(sp), prep=str(root), log=msgs.append)
    assert added == ["DOS-Good"]
    out = json.loads(sp.read_text())
    assert out[:2] == existing                      # untouched, same order
    assert [e["lib"] for e in out] == ["DOS-Zed", "DOS-Abe", "DOS-Good"]
    text = "\n".join(msgs)
    assert "copy protection" in text and "DOS-Other" in text
    assert "does not exist" in text and "already in the spec" in text


def test_dry_run_writes_nothing(tmp_path):
    root = tmp_path / "prep"
    sp = tmp_path / "spec.json"
    sp.write_text("[]")
    prep(root, "DOS-Good")
    assert mp.merge(["DOS-Good"], spec_path=str(sp), prep=str(root), dry=True,
                    log=lambda m: None) == ["DOS-Good"]
    assert sp.read_text() == "[]"
