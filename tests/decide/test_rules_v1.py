"""The decision rules v1 (C10.1, D-054): readings, sample consensus, the stage-2 mode, the
records request, and properties of the tree walk on the real tree v1."""

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from policylens import decide
from policylens.config import CRITERIA_DIR
from policylens.schemas import CriteriaTree, CriterionType
from tests.schemas.factories import evidence, leaf

PT = "C2.conservative"
TREE_V1 = CriteriaTree.model_validate_json(
    (CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
)
RED_V1 = json.loads(Path(CRITERIA_DIR / "red_flags.v1.json").read_text(encoding="utf-8"))[
    "red_flags"
]
OUTCOMES = {"AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION"}


# ---- One reading --------------------------------------------------------------------------


def test_an_unusable_reading_needs_a_person_whatever_its_evidence():
    l = leaf(PT, "at least four weeks")  # noqa: E741
    assert decide.reading_status(l, [evidence(PT, "SUPPORTS")], unusable=True, lost=()) == (
        "NEEDS_JUDGMENT"
    )


@pytest.mark.parametrize(
    ("ev", "lost", "expected"),
    [
        ([], {"SUPPORTS"}, "NEEDS_JUDGMENT"),  # a paraphrased support is never silence
        ([], {"REFUTES"}, "NEEDS_JUDGMENT"),  # nor a paraphrased refutation (D-002)
        ([evidence(PT, "SUPPORTS")], {"REFUTES"}, "NEEDS_JUDGMENT"),  # can't approve past it
        ([evidence(PT, "SUPPORTS")], {"SUPPORTS"}, "MET"),  # a lost duplicate support
        ([evidence(PT, "REFUTES")], {"SUPPORTS"}, "NEEDS_JUDGMENT"),
        ([evidence(PT, "REFUTES")], {"REFUTES"}, "NOT_MET"),
        ([], set(), "NOT_DOCUMENTED"),
    ],
)
def test_a_lost_citation_needs_a_person_only_where_it_could_change_the_status(ev, lost, expected):
    l = leaf(PT, "at least four weeks")  # noqa: E741
    assert decide.reading_status(l, ev, unusable=False, lost=lost) == expected


# ---- The samples combined -----------------------------------------------------------------


def test_with_no_usable_sample_nobody_has_read_the_chart():
    assert decide.combined_status(None, [], red_flag=False) == "NEEDS_JUDGMENT"
    with pytest.raises(ValueError, match="union"):
        decide.combined_status(None, ["MET"], red_flag=False)


@pytest.mark.parametrize(
    ("union", "per_sample", "red_flag", "expected"),
    [
        ("MET", ["MET", "MET", "NOT_DOCUMENTED"], True, "NEEDS_JUDGMENT"),  # rule 3 (D-021)
        ("MET", ["MET", "MET", "NOT_DOCUMENTED"], False, "MET"),  # not a red flag: 2 readings
        ("NOT_MET", ["NOT_MET", "NOT_DOCUMENTED", "NOT_MET"], True, "NOT_MET"),  # refuted vs
        # silent isn't a doubtful red flag
        ("NOT_MET", ["NOT_MET", "NEEDS_JUDGMENT", "NOT_MET"], True, "NEEDS_JUDGMENT"),
        ("MET", ["MET", "NOT_DOCUMENTED", "NOT_DOCUMENTED"], False, "NEEDS_JUDGMENT"),  # one
        ("MET", ["MET", "MET"], False, "MET"),
        ("MET", ["MET"], False, "NEEDS_JUDGMENT"),  # one working sample can't approve
    ],
)
def test_sample_consensus(union, per_sample, red_flag, expected):
    assert decide.combined_status(union, per_sample, red_flag=red_flag) == expected


def test_consensus_never_turns_a_non_met_union_into_met():
    for union in ("NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"):
        assert decide.combined_status(union, ["MET"] * 3, red_flag=False) == union


# ---- The stage-2 mode and the records request ---------------------------------------------


def _results(statuses):
    from tests.decide.test_aggregate import results_of

    return results_of(statuses)


def _all(status):
    return {leaf.id: ("NEEDS_JUDGMENT" if leaf.type == CriterionType.JUDGMENT else status)
            for leaf in TREE_V1.leaves()}  # fmt: skip


def test_advisory_mode_escalates_a_would_be_approval_and_changes_nothing_else():
    approve = _all("MET")
    assert decide.case_outcome(TREE_V1, _results(approve), red_flags=RED_V1, stage2="gate") == (
        "AUTO_APPROVE", [])  # fmt: skip
    assert decide.case_outcome(TREE_V1, _results(approve), red_flags=RED_V1,
                               stage2="advisory") == ("ESCALATE", [])  # fmt: skip
    silent = _all("NOT_DOCUMENTED")
    for mode in decide.STAGE2_MODES:
        got = decide.case_outcome(TREE_V1, _results(silent), red_flags=RED_V1, stage2=mode)
        assert got == decide.outcome(TREE_V1, _results(silent), red_flags=RED_V1)


def test_an_unknown_stage2_mode_is_refused():
    with pytest.raises(ValueError, match="stage2 must be"):
        decide.case_outcome(TREE_V1, _results(_all("MET")), red_flags=RED_V1, stage2="veto")


def test_the_records_request_is_track_as_wording_for_each_missing_leaf():
    # D-054 after Track A's review (Nov 17): requests.v1.json's text, via routing.missing_item.
    from policylens.criteria import routing

    items = decide.missing_items(TREE_V1, ["C2.conservative_mgmt", "C8.signed_order"])
    assert [i.criterion_id for i in items] == ["C2.conservative_mgmt", "C8.signed_order"]
    assert items == [routing.missing_item(TREE_V1, c)
                     for c in ("C2.conservative_mgmt", "C8.signed_order")]  # fmt: skip
    assert not items[1].description.startswith("Records showing:")


def test_a_frozen_tree_with_a_broken_or_missing_requests_file_raises(monkeypatch):
    # Track A's review of D-056 (Nov 17): for a frozen tree, no silent fallback to the claims.
    from policylens.criteria import routing

    good = routing.load_requests("v1")
    broken = dict(good, requests={k: v for k, v in good["requests"].items()
                                  if k != "C8.signed_order"})  # fmt: skip
    monkeypatch.setattr(routing, "load_requests", lambda version: broken)
    with pytest.raises(ValueError, match=r"frozen \(D-032\).*C8\.signed_order"):
        decide.missing_items(TREE_V1, ["C8.signed_order"])

    def absent(version):
        raise ValueError(f"no records requests for tree {version}")

    monkeypatch.setattr(routing, "load_requests", absent)
    with pytest.raises(ValueError, match="no records requests for tree v1"):
        decide.missing_items(TREE_V1, ["C8.signed_order"])


def test_a_tree_that_isnt_frozen_keeps_the_claims_fallback(monkeypatch):
    # Same version, other content: not the tree in frozen.json, so a file that doesn't cover
    # it falls back to the claims, as the test fixtures' trees do.
    from policylens.criteria import routing

    other = TREE_V1.model_copy(update={"policy_version": f"{TREE_V1.policy_version}-fixture"})
    assert decide.tree_sha256(other) != decide.tree_sha256(TREE_V1)
    good = routing.load_requests("v1")
    broken = dict(good, requests={k: v for k, v in good["requests"].items()
                                  if k != "C8.signed_order"})  # fmt: skip
    monkeypatch.setattr(routing, "load_requests", lambda version: broken)
    items = decide.missing_items(other, ["C8.signed_order"])
    assert items[0].description == f"Records showing: {other.node('C8.signed_order').claim}"


def test_a_chart_silent_on_care_and_on_red_flags_asks_for_care_records_first():
    # Track A's decision 5 (draft.md): C14, the no-red-flag path, comes first under C1. The old
    # shortest-path rule asked only for C4's trauma records here (one leaf against two).
    status = {n.id: "MET" for n in TREE_V1.leaves()}
    for cid in ("C2.conservative_mgmt", "C15.aggressive_treatment", *RED_V1):
        status[cid] = "NOT_DOCUMENTED"
    for n in TREE_V1.leaves():
        if n.type in decide.ALWAYS_ESCALATE:
            status[n.id] = "NEEDS_JUDGMENT"
    result, missing = decide.status_outcome(TREE_V1, status, red_flags=RED_V1)
    assert result == "INSUFFICIENT_DOCUMENTATION"
    assert missing == ["C2.conservative_mgmt", "C15.aggressive_treatment"]


# ---- Properties of the tree walk on tree v1 -----------------------------------------------

LEAVES = list(TREE_V1.leaves())
STATUS = st.sampled_from(["MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"])


@st.composite
def statuses(draw):
    """Any status per leaf, except that a JUDGMENT leaf is always NEEDS_JUDGMENT (§5)."""
    return {leaf.id: ("NEEDS_JUDGMENT" if leaf.type in decide.ALWAYS_ESCALATE else draw(STATUS))
            for leaf in LEAVES}  # fmt: skip


@settings(max_examples=400, deadline=None)
@given(statuses())
def test_the_tree_walk_keeps_every_invariant(status):
    result, missing = decide.status_outcome(TREE_V1, status, red_flags=RED_V1)
    assert result in OUTCOMES  # no denial, ever (D-001)
    assert (result == "AUTO_APPROVE") == decide.satisfied(TREE_V1.root, status)
    if result == "INSUFFICIENT_DOCUMENTATION":
        # D-002: the request names only NOT_DOCUMENTED leaves, and those records would
        # complete a path.
        assert missing and all(status[c] == "NOT_DOCUMENTED" for c in missing)
        assert decide.satisfied(TREE_V1.root, {**status, **dict.fromkeys(missing, "MET")})
        # D-021: never a records request while a red flag needs judgment.
        assert not any(status[f] == "NEEDS_JUDGMENT" for f in RED_V1)
    else:
        assert missing == []


@settings(max_examples=400, deadline=None)
@given(statuses(), st.data())
def test_refuting_a_silent_leaf_never_turns_an_escalation_into_a_records_request(status, data):
    result, _ = decide.status_outcome(TREE_V1, status, red_flags=RED_V1)
    silent = [c for c, s in status.items() if s == "NOT_DOCUMENTED"]
    if result != "ESCALATE" or not silent:
        return
    c = data.draw(st.sampled_from(silent))
    worse, _ = decide.status_outcome(TREE_V1, {**status, c: "NOT_MET"}, red_flags=RED_V1)
    assert worse == "ESCALATE"  # NOT_MET is never read as "missing" (D-002)


@settings(max_examples=300, deadline=None)
@given(statuses())
def test_a_doubtful_red_flag_never_asks_for_records(status):
    for f in RED_V1:
        doubted = {**status, f: "NEEDS_JUDGMENT"}
        result, _ = decide.status_outcome(TREE_V1, doubted, red_flags=RED_V1)
        assert result != "INSUFFICIENT_DOCUMENTATION"


def test_a_clear_red_flag_approves_on_its_own_path_with_no_four_week_wait():
    status = _all("NOT_DOCUMENTED")
    status.update({"C5.rf_cancer_infection": "MET", "C8.signed_order": "MET",
                   "C9.findings_documented": "MET", "C10.treatment_change": "MET",
                   "C12.first_lumbar_mri": "MET", "C2.conservative_mgmt": "NOT_MET"})  # fmt: skip
    assert decide.status_outcome(TREE_V1, status, red_flags=RED_V1) == ("AUTO_APPROVE", [])
