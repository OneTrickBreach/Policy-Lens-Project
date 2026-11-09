"""Card F1's rule-based drafter, on made-up policy text: one leaf per condition sentence,
typed by the ordered cue list, alternatives joined by OR, billing and process rules left out.
No sentence here is copied from the LCD."""

from datetime import date

import pytest

from policylens.criteria import rules_draft as rd
from policylens.schemas import Criterion, CriterionType, Document, PolicyManifest

RULES = rd.load_rules()
TEXT = "\n".join([
    "Coverage Rules",
    "A scan is required for each new episode. The scan must be ordered by the treating "
    "physician.",
    "Imaging is indicated when the patient has had symptoms lasting at least six weeks.",
    "Any of the following warning signs:",
    "Fever with back pain",
    "New bladder dysfunction",
    "",
    "Billing must use the correct codes on the claim.",
    "The contractor may request records if the service is not reasonable and necessary.",
    "Usually one scan is sufficient and only one scan must be performed. However, a second scan "
    "may be allowed providing the treating physician considers it needed to change treatment.",
    "A note about scheduling, with no condition at all.",
])  # fmt: skip


def policy() -> Document:
    return Document.build(kind="policy", owner_id="made-up", text=TEXT, source="test")


def leaves():
    return rd.transcribe(TEXT, 0, len(TEXT), RULES)


def texts():
    return [(TEXT[leaf.start : leaf.end], leaf.type, leaf.group) for leaf in leaves()]


def test_one_leaf_per_condition_and_a_continuing_sentence_joins_its_condition():
    clauses = [c for c, _, _ in texts()]
    assert clauses[0] == ("A scan is required for each new episode. The scan must be ordered by "
                          "the treating physician.")  # fmt: skip
    assert (
        "Imaging is indicated when the patient has had symptoms lasting at least six weeks."
        in clauses
    )
    assert not any("scheduling" in c for c in clauses)


def test_billing_coding_and_the_contractors_process_are_left_out():
    clauses = " ".join(c for c, _, _ in texts())
    assert "Billing" not in clauses and "contractor" not in clauses


def test_types_judgment_first_then_durations_then_objective():
    typed = {c[:20]: t for c, t, _ in texts()}
    assert typed["A scan is required f"] == "objective"
    assert typed["Imaging is indicated"] == "temporal"
    assert typed["a second scan may be"] == "judgment"  # "considers", "needed to"
    assert rd._type("symptoms for four weeks, as the physician considers reasonable", RULES) == (
        "judgment"
    )  # judgment is checked before duration


def test_a_listed_lead_in_and_a_however_exception_each_make_an_or():
    rows = texts()
    listed = [c for c, _, g in rows if c in ("Fever with back pain", "New bladder dysfunction")]
    assert len(listed) == 2
    groups = {g for c, _, g in rows if c in listed}
    assert len(groups) == 1 and None not in groups
    usual = next(g for c, _, g in rows if c.startswith("Usually one scan"))
    exception = next(g for c, _, g in rows if c.startswith("a second scan"))
    assert usual == exception is not None  # "However," is dropped from the clause
    assert {g for _, _, g in rows if g is not None} == groups | {usual}


def test_the_claim_quotes_the_clause_whole_so_it_never_narrows_it():
    for leaf in leaves():
        assert TEXT[leaf.start : leaf.end] in leaf.claim


def test_the_draft_is_a_tree_stage_1_accepts():
    manifest = PolicyManifest(id="LCD L34220", url="https://example.invalid", version="40",
                              sha256="0" * 64, policy_text_sha256=policy().sha256,
                              retrieved_on=date(2026, 11, 3))  # fmt: skip
    d = rd.draft(policy(), 0, len(TEXT), manifest, RULES)
    assert d.problems == [] and d.tree is not None
    assert [c.operator for c in d.tree.root.children].count("OR") == 2


@pytest.mark.parametrize(
    ("leaf", "expected"),
    [((0, 10), 1.0), ((0, 5), 0.5), ((20, 30), 0.0)],
)
def test_overlap_is_shared_characters_over_the_union(leaf, expected):
    doc = policy()
    ref = Criterion(id="C1.x", text=TEXT[0:10], policy_source=doc.span(0, 10), operator="LEAF",
                    type=CriterionType.OBJECTIVE, claim="x")  # fmt: skip
    got = rd.overlap(rd.Leaf("d", leaf[0], leaf[1], "objective", "c"), ref)
    assert got == pytest.approx(expected)


def test_evaluate_counts_matches_spurious_leaves_and_dangerous_typing():
    doc = policy()
    ref = Criterion(id="C9.judge", text=TEXT[0:40], policy_source=doc.span(0, 40),
                    operator="LEAF", type=CriterionType.JUDGMENT, claim="x")  # fmt: skip
    drafted = [rd.Leaf("d1", 0, 40, "objective", "c"), rd.Leaf("d2", 100, 120, "objective", "c")]
    v = rd.evaluate(drafted, [ref])
    assert v["clause_matched"] == 1 and v["clause_and_type"] == 0
    assert v["dangerous_typing"] == [["C9.judge", "d1"]] and v["spurious"] == ["d2"]
