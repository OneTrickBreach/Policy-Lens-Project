"""B0, the keyword and rule matcher, on hand-written synthetic notes."""

import json
from datetime import datetime

import pytest

from policylens.baselines import BASELINE_PREFIX, is_baseline
from policylens.baselines.b0_keywords import (
    VERIFIER,
    Rule,
    RuleSet,
    decide_case,
    load_rules,
    longest_duration_weeks,
)
from policylens.schemas import CriterionType, Decision
from tests.schemas.factories import leaf, tree
from tests.verify.test_span import doc_of, make_case

RED, PT = "C1.red_flag", "C2.conservative"
RULES = {
    RED: Rule(supports=(r"saddle anesthesia", r"cauda equina")),
    PT: Rule(supports=(r"physical therapy", r"\bPT\b"), min_weeks=4),
}
WHEN = datetime(2026, 10, 28, 12, 0)


def run(*notes, rules=RULES, t=None, version="v0"):
    case = make_case(*(doc_of(n) for n in notes))
    ruleset = RuleSet(version, rules)
    return decide_case(
        case, t or tree(), ruleset, red_flags=[RED], commit="abc1234", created_at=WHEN
    )


def status(decision: Decision) -> dict[str, str]:
    return {r.criterion_id: r.status for r in decision.criterion_results}


def test_six_weeks_of_pt_approves_and_cites_the_sentence():
    d = run("Patient completed six weeks of physical therapy.\nDenies saddle anesthesia.")
    assert d.outcome == "AUTO_APPROVE"
    assert status(d) == {RED: "NOT_MET", PT: "MET"}  # "Denies ..." is negated
    [pt] = next(r for r in d.criterion_results if r.criterion_id == PT).evidence
    assert pt.span.quote == "Patient completed six weeks of physical therapy."
    assert pt.span_verified and pt.verifier == VERIFIER and is_baseline(pt.verifier)


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        # A stated duration that is too short refutes: NOT_MET, never NOT_DOCUMENTED (D-002).
        ("Completed a two-week course of PT.", "NOT_MET"),
        ("No physical therapy for 6 weeks.", "NOT_MET"),  # negated
        # No duration stated: B0 can't tell, so it says nothing.
        ("Started physical therapy last week.", "NOT_DOCUMENTED"),
        # Review: a duration elsewhere in the sentence isn't the PT's duration.
        ("Back pain for 3 months; started PT last week.", "NOT_DOCUMENTED"),
        # Review: contracted negation.
        ("He hasn't had physical therapy in the last 6 weeks.", "NOT_MET"),
        # Review: "despite" ends the negation's scope.
        ("Not improved despite physical therapy for 6 weeks.", "MET"),
        ("Three months of physical therapy without relief.", "MET"),
        ("Physical therapy for 1 yr, no improvement.", "MET"),
        ("Twenty weeks of PT.", "MET"),
    ],
)
def test_the_temporal_leaf_reads_duration_and_negation_in_its_clause(note, expected):
    assert status(run(note))[PT] == expected


def test_too_short_care_asks_a_nurse_not_for_more_records():
    d = run("Completed a two-week course of PT.\nDenies saddle anesthesia.")
    assert status(d) == {RED: "NOT_MET", PT: "NOT_MET"}
    assert d.outcome == "ESCALATE" and d.missing_documentation == []


def test_a_silent_chart_asks_for_records_instead_of_denying():
    d = run("Seen for low back pain. Ibuprofen as needed.")
    assert d.outcome == "INSUFFICIENT_DOCUMENTATION"
    assert d.missing_documentation and all(
        m.description.startswith("Records showing:") for m in d.missing_documentation
    )


def test_a_negated_red_flag_with_silent_pt_asks_for_the_pt_records():
    d = run("Denies saddle anesthesia.")
    assert status(d) == {RED: "NOT_MET", PT: "NOT_DOCUMENTED"}
    assert d.outcome == "INSUFFICIENT_DOCUMENTATION"
    assert [m.criterion_id for m in d.missing_documentation] == [PT]


def test_a_judgment_leaf_needs_no_rule_and_always_escalates_it():
    t = tree(
        root=tree().root.model_copy(
            update={"children": [leaf(RED, "red flags"),
                                 leaf(PT, "reasonable trial", CriterionType.JUDGMENT)]}
        )
    )  # fmt: skip
    d = run("Six weeks of physical therapy.", rules={RED: RULES[RED]}, t=t)
    assert status(d)[PT] == "NEEDS_JUDGMENT"


def test_a_missing_rule_for_an_automatable_leaf_is_an_error():
    with pytest.raises(ValueError, match="no rule"):
        run("Anything.", rules={RED: RULES[RED]})


def test_rules_for_another_tree_version_are_refused():
    with pytest.raises(ValueError, match="rules are for tree v1"):
        run("Six weeks of physical therapy.", version="v1")


def test_the_decision_records_its_provenance():
    d = run("Patient completed six weeks of physical therapy.")
    assert d.provenance.models == {"b0": VERIFIER}
    assert VERIFIER.startswith(BASELINE_PREFIX)
    assert d.provenance.git_sha == "abc1234" and d.provenance.tree_version == "v0"
    assert d.confidence_components.all_spans_verified


@pytest.mark.parametrize(
    ("text", "weeks"),
    [
        ("six weeks of PT", 6.0),
        ("PT x 3 months", 13.0),
        ("a 10-day course", 10 / 7),
        ("2 wks then 4 weeks", 4.0),
        ("two years of pain", 104.0),
        ("for a month", 52 / 12),
        ("last week", None),
    ],
)
def test_durations_are_read_in_weeks(text, weeks):
    got = longest_duration_weeks(text)
    assert got == weeks if weeks is None else got == pytest.approx(weeks)


def test_rules_load_from_json(tmp_path):
    path = tmp_path / "b0_rules.v0.json"
    path.write_text(
        json.dumps({"tree_version": "v0", "rules": {PT: {"supports": ["PT"], "min_weeks": 4}}}),
        encoding="utf-8",
    )
    ruleset = load_rules(path)
    assert ruleset.tree_version == "v0"
    assert ruleset.rules[PT].min_weeks == 4 and ruleset.rules[PT].refutes == ()


ROS = "He denies any saddle anesthesia, bowel or bladder dysfunction, or lower extremity weakness."


def test_a_wider_negation_window_reaches_the_end_of_a_denied_list():
    weak = {RED: Rule(supports=(r"weakness",)), PT: RULES[PT]}
    assert status(run(ROS, rules=weak))[RED] == "MET"  # five words back miss "denies"
    wide = {RED: Rule(supports=(r"weakness",), negation_window=30), PT: RULES[PT]}
    assert status(run(ROS, rules=wide))[RED] == "NOT_MET"


def test_on_negation_ignore_makes_a_denial_say_nothing():
    quiet = {RED: Rule(supports=(r"saddle anesthesia",), on_negation="ignore"), PT: RULES[PT]}
    assert status(run("Denies saddle anesthesia.", rules=quiet))[RED] == "NOT_DOCUMENTED"
    assert status(run("Denies saddle anesthesia."))[RED] == "NOT_MET"


@pytest.mark.parametrize("bad", [{"on_negation": "flip"}, {"negation_window": 0}])
def test_bad_negation_options_are_refused(bad):
    with pytest.raises(ValueError):
        Rule(supports=("x",), **bad)


def test_negation_options_load_from_json(tmp_path):
    path = tmp_path / "b0_rules.v0.json"
    rule = {"supports": ["x"], "negation_window": 30, "on_negation": "ignore"}
    path.write_text(json.dumps({"tree_version": "v0", "rules": {RED: rule}}), encoding="utf-8")
    loaded = load_rules(path).rules[RED]
    assert (loaded.negation_window, loaded.on_negation) == (30, "ignore")
