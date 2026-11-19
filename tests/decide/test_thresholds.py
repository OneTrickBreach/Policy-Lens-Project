"""Rule 5 (C10.2, D-055): the risk–coverage curve, the operating point rule, and the
threshold in the outcome."""

import math

import pytest

from policylens import decide
from policylens.decide import thresholds as th
from tests.decide.test_rules_v1 import RED_V1, TREE_V1, _all, _results


def P(cid, conf, gold="AUTO_APPROVE", would=True, pool="gold"):  # noqa: N802
    return th.Point(cid, pool, would, conf, gold)


def test_the_curve_counts_approvals_and_false_ones_at_each_threshold():
    pts = [P("a", 0.9), P("b", 0.6, gold="ESCALATE"), P("c", 0.3), P("d", 0.8, would=False)]
    rows = th.curve(pts)
    assert [r["threshold"] for r in rows] == [0.3, 0.6, 0.9, None]
    assert [(r["approved"], r["false_approvals"]) for r in rows] == [(3, 1), (2, 1), (1, 0),
                                                                     (0, 0)]  # fmt: skip
    assert rows[0]["coverage"]["point"] == pytest.approx(3 / 4)
    assert rows[-1]["risk"] is None


def test_the_operating_point_is_the_lowest_threshold_with_no_false_approval_in_any_pool():
    gold = [P("a", 0.9), P("b", 0.6, gold="ESCALATE"), P("c", 0.3)]
    silver = [P("s1", 0.7, pool="silver"), P("s2", 0.75, gold="INSUFFICIENT_DOCUMENTATION",
                                              pool="silver")]  # fmt: skip
    op = th.operating_point({"gold": gold, "silver": silver})
    assert op == {"threshold": 0.9, "approves": True, "approved": {"gold": 1, "silver": 0}}
    assert th.operating_point({"gold": [P("a", 0.5), P("b", 0.4)]})["threshold"] == 0.4


def test_no_threshold_when_the_most_confident_approval_is_false_or_nothing_would_approve():
    op = th.operating_point({"gold": [P("a", 0.9, gold="ESCALATE"), P("b", 0.5)]})
    assert op["approves"] is False and op["threshold"] is None
    assert op["reason"] == "every threshold leaves a false approval"
    none = th.operating_point({"gold": [P("a", 0.9, would=False)]})
    assert none["reason"] == "no case would approve in gate mode"


def test_a_verifier_with_no_recorded_point_gets_an_infinite_threshold():
    assert th.threshold_for("an unrecorded verifier") == math.inf


def test_every_recorded_point_is_its_committed_curves_operating_point():
    import json

    from policylens.config import RESULTS_DIR

    found = {}
    for curve in RESULTS_DIR.glob("*-c10.2-risk-coverage-*/curve.json"):
        config = json.loads((curve.parent / "config.json").read_text(encoding="utf-8"))
        op = json.loads(curve.read_text(encoding="utf-8"))["operating_point"]
        found[config["verifier"]] = op["threshold"]
    rows = th.row_points()  # other rows' files (raises on a bad one)
    for verifier, tau in {**th.OPERATING_POINTS, **rows}.items():
        assert found.get(verifier) == tau, verifier
    # A verifier whose curve approves nothing has no recorded point, so it approves nothing.
    for verifier, tau in found.items():
        if tau is None:
            assert verifier not in th.OPERATING_POINTS and verifier not in rows


def test_every_row_points_file_names_its_curve_and_a_row_of_the_freeze_record():
    import json

    from policylens.config import REPO_ROOT
    from policylens.eval.row_freeze import ROWS

    for path in sorted(th.ROW_POINTS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["row"] in ROWS and data["row"] not in ("F3/policylens", "F2/deep"), path
        assert path.stem == data["row"].replace("/", "-"), path
        curve = REPO_ROOT / data["curve"]
        config = json.loads((curve / "config.json").read_text(encoding="utf-8"))
        op = json.loads((curve / "curve.json").read_text(encoding="utf-8"))["operating_point"]
        assert (config["verifier"], op["threshold"]) == (data["verifier"], data["threshold"])


def _point_file(directory, name="F2-classical", **over):
    import json

    data = {"row": "F2/classical", "verifier": "classical-f2-v1@0123456789ab",
            "threshold": 0.5, "curve": "evals/results/x", "note": "a test"} | over  # fmt: skip
    (directory / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


def test_another_rows_point_comes_from_its_own_file(tmp_path, monkeypatch):
    _point_file(tmp_path)
    _point_file(tmp_path, "F3-classical", row="F3/classical", threshold=0.85,
                verifier="baseline:classical-f3-v1@ba9876543210")  # fmt: skip
    monkeypatch.setattr(th, "ROW_POINTS_DIR", tmp_path)
    assert th.threshold_for("classical-f2-v1@0123456789ab") == 0.5
    assert th.threshold_for("baseline:classical-f3-v1@ba9876543210") == 0.85
    assert th.threshold_for("classical-f2-v1@ffffffffffff") == math.inf  # other weights
    own = next(iter(th.OPERATING_POINTS))
    assert th.threshold_for(own) == th.OPERATING_POINTS[own]


@pytest.mark.parametrize(("over", "why"), [
    ({"verifier": next(iter(th.OPERATING_POINTS))}, "isn't another row's model"),
    ({"verifier": "MoritzLaurer/DeBERTa-v3-large@b3546ea6b034"}, "isn't another row's model"),
    ({"verifier": "classical-f2-v1"}, "isn't another row's model"),  # no weights hash
    ({"threshold": 1.5}, r"in \[0, 1\]"),
    ({"threshold": float("nan")}, r"in \[0, 1\]"),
    ({"threshold": True}, r"in \[0, 1\]"),
    ({"extra": 1}, "exactly"),
])  # fmt: skip
def test_a_bad_row_points_file_is_refused(tmp_path, over, why):
    _point_file(tmp_path, **over)
    with pytest.raises(ValueError, match=why):
        th.row_points(tmp_path)


def test_a_row_file_can_never_take_policylenss_own_point(tmp_path, monkeypatch):
    # A plugin-shaped name with a point in thresholds.py is refused, so no file overrides one.
    name = "classical-x@0123456789ab"
    monkeypatch.setitem(th.OPERATING_POINTS, name, 0.3)
    _point_file(tmp_path, verifier=name)
    with pytest.raises(ValueError, match="has its point in thresholds.py"):
        th.row_points(tmp_path)


def test_one_verifier_in_two_row_files_is_refused(tmp_path):
    _point_file(tmp_path)
    _point_file(tmp_path, "F3-classical", row="F3/classical")
    with pytest.raises(ValueError, match="already has a point"):
        th.row_points(tmp_path)


def test_rule_5_in_the_outcome():
    results = _results(_all("MET"))
    kw = {"red_flags": RED_V1, "stage2": "gate"}
    assert decide.case_outcome(TREE_V1, results, confidence=0.8, threshold=0.7, **kw)[0] == (
        "AUTO_APPROVE")  # fmt: skip
    assert decide.case_outcome(TREE_V1, results, confidence=0.6, threshold=0.7, **kw)[0] == (
        "ESCALATE")  # fmt: skip
    assert decide.case_outcome(TREE_V1, results, confidence=0.6, threshold=math.inf,
                               **kw)[0] == "ESCALATE"  # fmt: skip
    with pytest.raises(ValueError, match="needs the case's confidence"):
        decide.case_outcome(TREE_V1, results, threshold=0.7, **kw)
    # Rule 5 only ever stops an approval: other outcomes stand.
    silent = _results(_all("NOT_DOCUMENTED"))
    assert decide.case_outcome(TREE_V1, silent, confidence=0.0, threshold=0.9, **kw) == (
        decide.outcome(TREE_V1, silent, red_flags=RED_V1))  # fmt: skip
