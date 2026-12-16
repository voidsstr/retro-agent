"""knowledge/evalrun.py: the injection-gate calibration (DESIGN.md §12.9).

What must hold:
- a threshold is judged on the answerable cases the search REACHED (a relevant
  hit among the k an injection considers). The gate cannot keep an answer the
  search never found, so judged on every answerable case no threshold
  qualifies while recall@4 is under 85 %: on the live store (2026-12-16) no
  threshold kept more than 77 % of the answerable cases, and the eval chose
  none. The share of every answerable case is still reported;
- of the thresholds within both bounds the choice keeps the most reached
  answers, then injects the fewest no_answer cases, then takes the middle of
  the tied run - not simply the lowest, which on the live store injected a
  second no_answer case and kept no extra answer.
"""
from __future__ import annotations

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import evalrun  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))


class Chunks:
    def text(self, db, cid):
        return f"chunk {db}:{cid}"


def hit(ref, cos, n):
    return {"db": "index", "chunk_id": n, "ref": ref, "cos": cos, "fts_rank": None, "heading": "h",
            "text": "plain words only", "terms": []}


def evaluate(tmp_path, ans, no):
    """ans: per answerable case, the cosine of its relevant hit, ranked second
    behind an unrelated one at 0.90 (None: the search never reached it); no:
    per no_answer case, the cosine of its only hit. Every question has >= 3
    content terms, so should_inject passes and only gate_pass decides - on the
    cosine, as no hit carries an FTS rank."""
    cases, hits = [], {}
    for i, c in enumerate(ans):
        q = f"how does the relay number {i} work on the tower"
        cases.append({"q": q, "kind": "answerable", "relevant": [{"ref": f"doc:a{i}"}]})
        hits[q] = [hit("doc:other", 0.90, 1000 + i)] + ([] if c is None else [hit(f"doc:a{i}", c, i)])
    for i, c in enumerate(no):
        q = f"who painted the famous ceiling number {i} in rome"
        cases.append({"q": q, "kind": "no_answer"})
        hits[q] = [hit(f"doc:n{i}", c, 2000 + i)]

    def search(q, purpose, k):
        return {"mode": "hybrid", "hits": hits[q][:k], "terms": q.split()}

    cfg = kconfig.load_config(tmp_path / "no-override.json")
    return evalrun.evaluate(search, cases, Chunks(), cfg)


def row(out, t):
    return next(r for r in out["gate"]["table"] if r["min_cos"] == t)


# Two answers reached (kept up to 0.80 and 0.66), one never reached; one
# no_answer case injected up to 0.63, another up to 0.60, eight never.
ANS, NO = [0.80, 0.66, None], [0.63, 0.60] + [0.40] * 8


def test_the_threshold_is_judged_on_the_cases_the_search_reached(tmp_path):
    out = evaluate(tmp_path, ANS, NO)
    g = out["gate"]
    assert (g["answerable"], g["reached"], g["no_answer"]) == (3, 2, 10)
    assert row(out, 0.60) == {"min_cos": 0.6, "answerable_kept": 0.667, "reached_kept": 1.0,
                              "no_answer_injected": 0.2}
    assert row(out, 0.61) == {"min_cos": 0.61, "answerable_kept": 0.667, "reached_kept": 1.0,
                              "no_answer_injected": 0.1}
    assert row(out, 0.64) == {"min_cos": 0.64, "answerable_kept": 0.667, "reached_kept": 1.0,
                              "no_answer_injected": 0.0}
    assert row(out, 0.67) == {"min_cos": 0.67, "answerable_kept": 0.333, "reached_kept": 0.5,
                              "no_answer_injected": 0.0}
    # Judged on every answerable case (at most 2 of 3) nothing would qualify.
    assert all(r["answerable_kept"] < evalrun.MIN_KEPT for r in g["table"])
    assert g["chosen_min_cos"] is not None


def test_the_choice_injects_the_fewest_and_takes_the_middle_of_the_tie(tmp_path):
    # 0.61-0.66 qualify and all keep both reached answers. The lowest, 0.61,
    # injects a no_answer case for nothing; 0.64-0.66 inject none, and 0.65 is
    # their middle.
    assert evaluate(tmp_path, ANS, NO)["gate"]["chosen_min_cos"] == 0.65


def test_the_choice_keeps_the_most_answers_before_injecting_the_fewest(tmp_path):
    # Eight answers reached, one kept only up to 0.62 (7 of 8 = 0.875 qualifies
    # above it); one no_answer case (10 %, within bounds) injected up to 0.65.
    # Keeping the eighth answer wins: 0.55-0.62 keep all eight, inject equally,
    # and 0.58 is their lower middle. Fewest-injected first would choose 0.70,
    # the lowest qualifying threshold 0.55.
    out = evaluate(tmp_path, [0.80] * 7 + [0.62], [0.65] + [0.40] * 9)
    assert row(out, 0.62)["reached_kept"] == 1.0 and row(out, 0.63)["reached_kept"] == 0.875
    assert row(out, 0.65)["no_answer_injected"] == 0.1 and row(out, 0.66)["no_answer_injected"] == 0.0
    assert out["gate"]["chosen_min_cos"] == 0.58


def test_recall_still_counts_every_answerable_case(tmp_path):
    rc = evaluate(tmp_path, ANS, NO)["recall"]
    assert rc["cases"] == 3 and rc["at5"] == 0.667 and rc["missed_cases"] == [3]


def test_nothing_reached_chooses_nothing(tmp_path):
    g = evaluate(tmp_path, [None, None], [0.40] * 10)["gate"]
    assert g["reached"] == 0 and all(r["reached_kept"] is None for r in g["table"])
    assert g["chosen_min_cos"] is None


def test_too_many_no_answer_cases_injected_chooses_nothing(tmp_path):
    # Two of ten no_answer cases pass at every threshold: none is within bounds.
    g = evaluate(tmp_path, [0.80], [0.90, 0.90] + [0.40] * 8)["gate"]
    assert all(r["no_answer_injected"] == 0.2 for r in g["table"])
    assert g["chosen_min_cos"] is None
