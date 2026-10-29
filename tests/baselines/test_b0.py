"""B0, the keyword and rule matcher, on hand-written synthetic notes."""

import json
from datetime import datetime

import pytest

from policylens.baselines import BASELINE_PREFIX, is_baseline
from policylens.baselines.b0_keywords import (
    VERIFIER,
    Rule,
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


def run(*notes, rules=RULES, t=None):
    case = make_case(*(doc_of(n) for n in notes))
    return decide_case(case, t or tree(), rules, commit="abc1234", created_at=WHEN)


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
    "note",
    [
        "Started physical therapy last week.",  # the near-miss: no duration
        "Completed a two-week course of PT.",  # too short
        "No physical therapy for 6 weeks.",  # negated
    ],
)
def test_short_or_negated_care_does_not_meet_the_temporal_leaf(note):
    assert status(run(note))[PT] != "MET"


def test_months_count_as_weeks():
    assert status(run("Three months of physical therapy without relief."))[PT] == "MET"


def test_a_silent_chart_asks_for_records_instead_of_denying():
    d = run("Seen for low back pain. Ibuprofen as needed.")
    assert d.outcome == "INSUFFICIENT_DOCUMENTATION"
    assert d.missing_documentation and all(
        m.description.startswith("Records showing:") for m in d.missing_documentation
    )


def test_a_negated_red_flag_and_no_pt_escalates_or_asks_but_never_denies():
    d = run("Denies saddle anesthesia.")
    assert d.outcome in {"ESCALATE", "INSUFFICIENT_DOCUMENTATION"}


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
    version, rules = load_rules(path)
    assert version == "v0" and rules[PT].min_weeks == 4 and rules[PT].refutes == ()
