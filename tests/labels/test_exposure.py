"""Dev-test exposure check (D-042): exposed-only phrases, the scan, and the holdout guard, on
synthetic text."""

import pytest

from policylens import config
from policylens.labels import exposure as ex

READ = {"lbp-dt1": "Patient reports a sudden zigzag tingling along the left heel today.",
        "lbp-dt2": "Plain chart with low back pain for six weeks after lifting."}  # fmt: skip
REFERENCE = ["Plain chart with low back pain for six weeks after lifting.",
             "Physical therapy for six weeks with no relief."]  # fmt: skip


def test_tokens_are_lowercased_words_with_their_lines():
    assert ex.tokens("No Fever.\n\nTemp 38.9") == [("no", 1), ("fever", 1), ("temp", 3),
                                                   ("38", 3), ("9", 3)]  # fmt: skip


def test_exposed_only_phrases_are_those_no_reference_text_holds():
    phrases = ex.exposed_only(READ, REFERENCE, n=4)
    assert ("sudden", "zigzag", "tingling", "along") in phrases
    assert phrases[("sudden", "zigzag", "tingling", "along")] == {"lbp-dt1"}
    assert not any(c == {"lbp-dt2"} for c in phrases.values())  # all of it is in train


def test_exposed_cases_are_round_1s_dev_test_singles():
    plan = {"shared": ["lbp-v1"], "single": {"ta": ["lbp-v2", "lbp-dt1"], "tb": ["lbp-dt2"]}}
    part = {"lbp-v1": "validation", "lbp-v2": "validation", "lbp-dt1": "dev-test",
            "lbp-dt2": "dev-test"}  # fmt: skip
    assert ex.exposed_cases(plan, part) == {"lbp-dt1": "ta", "lbp-dt2": "tb"}


def test_a_target_holding_an_exposed_only_phrase_is_a_hit_without_the_phrase():
    phrases = ex.exposed_only(READ, REFERENCE, n=4)
    readers = {"lbp-dt1": "ta", "lbp-dt2": "tb"}
    rules = 'KEYWORDS = [\n    "fever",\n    "Sudden zigzag   tingling along",\n]\n'
    hits = ex.scan({"rules.py": rules, "clean.py": "six weeks after lifting\n"}, phrases,
                   readers, n=4)  # fmt: skip
    assert hits == [ex.Hit("rules.py", 3, 1, ("ta",))]
    assert "zigzag" not in repr(hits)  # the report names places, never dev-test text


def test_a_phrase_across_lines_is_reported_once_where_it_starts():
    phrases = ex.exposed_only(READ, REFERENCE, n=4)
    hits = ex.scan({"p.txt": "a sudden zigzag\ntingling along"}, phrases, {"lbp-dt1": "ta"}, n=4)
    assert [(h.path, h.line) for h in hits] == [("p.txt", 1)]


def test_targets_skip_excluded_trees_caches_and_other_files(tmp_path):
    (tmp_path / "rows").mkdir()
    (tmp_path / "rows" / "b0.json").write_text("{}")
    (tmp_path / "rows" / "model.bin").write_bytes(b"\0")
    (tmp_path / "rows" / "__pycache__").mkdir()
    (tmp_path / "rows" / "__pycache__" / "x.py").write_text("")
    (tmp_path / "gen").mkdir()
    (tmp_path / "gen" / "banks.py").write_text("")
    files = ex.target_files([tmp_path], [tmp_path / "gen"])
    assert [f.name for f in files] == ["b0.json"]


def test_a_guarded_target_is_refused_and_a_guarded_file_is_skipped(tmp_path):
    with pytest.raises(SystemExit, match="holdout"):
        ex.target_files([config.CASES_HOLDOUT_DIR])
    with pytest.raises(SystemExit, match="holdout"):
        ex.target_files([tmp_path / "silver_holdout.jsonl"])
    (tmp_path / "notes_holdout.txt").write_text("x")
    (tmp_path / "rules.txt").write_text("x")
    assert [f.name for f in ex.target_files([tmp_path])] == ["rules.txt"]
