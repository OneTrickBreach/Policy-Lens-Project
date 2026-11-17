"""NegEx cues and scope (classical rows, shared): on sentences written for these tests."""

import pytest

from policylens.classical import negex


def _scoped(text):
    return [text[n.scope_start : n.scope_end] for n in negex.negations(text)]


def _neg(text, word):
    i = text.index(word)
    return negex.is_negated(text, i, i + len(word))


def test_a_pre_cue_negates_the_words_after_it_and_keeps_offsets():
    text = "Patient denies fever and chills."
    (n,) = negex.negations(text)
    assert (n.cue, n.direction) == ("denies", "pre")
    assert text[n.cue_start : n.cue_end] == "denies"
    assert text[n.scope_start : n.scope_end] == "fever and chills"


def test_the_scope_is_at_most_the_window():
    text = "Denies fever, chills, night sweats, weight loss, or rigors."
    assert _scoped(text) == ["fever, chills, night sweats, weight"]
    assert negex.WINDOW == 5
    assert _scoped("No a b c d e f g")[0] == "a b c d e"


def test_a_comma_keeps_a_list_negated():
    text = "Negative for fever, chills, or weight loss."
    assert _neg(text, "chills") and _neg(text, "weight")


@pytest.mark.parametrize(
    "text",
    [
        "No numbness; worsening weakness in the left leg.",
        "No numbness but worsening weakness in the left leg.",
        "Denies numbness, reports worsening weakness in the left leg.",
        "No numbness. Worsening weakness in the left leg.",
        "No numbness\nWorsening weakness in the left leg.",
    ],
)
def test_a_compound_negation_leaves_the_finding_after_the_break_unnegated(text):
    assert _neg(text, "numbness")
    assert not _neg(text, "weakness")


def test_a_comma_alone_is_negexs_known_miss():
    # documented in the module: a bare comma doesn't end the scope
    assert _neg("No numbness, worsening weakness.", "weakness")


def test_a_post_cue_negates_the_words_before_it():
    text = "Fracture was ruled out on the film."
    (n,) = negex.negations(text)
    assert (n.cue, n.direction) == ("was ruled out", "post")
    assert text[n.scope_start : n.scope_end] == "Fracture"
    assert _neg("Infection is unlikely.", "Infection")


def test_a_post_scope_stops_at_a_terminator_or_break():
    assert not _neg("Reports leg pain; fracture is unlikely.", "leg")
    assert not _neg("Leg pain but fracture is unlikely.", "Leg")


@pytest.mark.parametrize(
    "text",
    [
        "No change in the back pain.",
        "Walks without difficulty.",
        "Not only back pain, also leg pain.",
    ],
)
def test_a_pseudo_negation_negates_nothing(text):
    assert negex.negations(text) == []


def test_the_longest_cue_wins_and_absent_alone_is_not_a_cue():
    (n,) = negex.negations("No evidence of cauda equina.")
    assert n.cue == "No evidence of"
    assert negex.negations("Absent ankle reflexes on the left.") == []
    assert [n.direction for n in negex.negations("Ankle reflexes are absent.")] == []
    assert [n.direction for n in negex.negations("The reflex is absent.")] == ["post"]


def test_a_cue_with_nothing_after_it_has_an_empty_scope():
    (n,) = negex.negations("Bowel changes: none.")
    assert n.scope_start == n.scope_end


def test_features_count_cues_and_the_scoped_share():
    f = negex.features("Denies fever. Reports leg pain.")
    assert f == {"neg_cues": 1.0, "neg_pre": 1.0, "neg_post": 0.0, "neg_scoped_share": 1 / 5}
    assert negex.features("") == {"neg_cues": 0.0, "neg_pre": 0.0, "neg_post": 0.0,
                                  "neg_scoped_share": 0.0}  # fmt: skip


def test_case_does_not_matter():
    assert _neg("DENIES FEVER.", "FEVER") and _neg("no fever.", "fever")
