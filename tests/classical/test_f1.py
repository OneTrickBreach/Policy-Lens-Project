"""F1/classical (card F1's classical row) on text written here, never the policy itself."""

from types import SimpleNamespace

import pytest

from policylens.classical import f1
from policylens.criteria import rules_draft
from policylens.criteria.rules_draft import load_rules
from policylens.ingest import lcd

RULES = load_rules()


def _leaf(start, end, kind="objective"):
    span = SimpleNamespace(start_char=start, end_char=end)
    return SimpleNamespace(id=f"R{start}", type=SimpleNamespace(value=kind), policy_source=span)


def _unit(start, end, group=3, text="The order must be signed."):
    return f1.Unit(start, end, text, f1.VALIDATION_SECTION, start, 0, False, False, False,
                   group=group)  # fmt: skip


def _sentences(*texts, section=f1.VALIDATION_SECTION):
    return [f1.Unit(i, i + 1, t, section, i, 0, False, False, False) for i, t in enumerate(texts)]


def test_the_group_rule_gives_every_validation_sentence_a_group():
    us = f1.assign_groups(_sentences(
        "Documentation Requirements", "The order must be signed.",
        "Lumbar MRI abnormalities alone do not validate it.", "Findings must be documented.",
        "The contractor may request medical records from the physician.",
        "Clinics must be enrolled.", "Utilization Guidelines", "Normally one MRI suffices.",
        "Payment will be allowed for multiple scans."))  # fmt: skip
    assert [u.group for u in us] == [5, 5, 3, 3, 3, 5, 4, 4, 4]
    test = f1.assign_groups(_sentences("A red flag is present.", section=f1.TEST_SECTION))
    assert [u.group for u in test] == ["test"]


@pytest.mark.parametrize("texts", [
    ("Lumbar MRI abnormalities alone.", "Utilization Guidelines"),  # group 3 never closes
    ("Lumbar MRI abnormalities alone.", "The contractor may request medical records.",
     "Lumbar MRI abnormalities alone, again.", "Utilization Guidelines"),  # opens twice
    ("The contractor may request medical records.", "Lumbar MRI abnormalities alone.",
     "Utilization Guidelines"),  # closes before it opens
])  # fmt: skip
def test_the_group_rule_refuses_a_text_it_does_not_fit(texts):
    with pytest.raises(ValueError, match="group rule"):
        f1.assign_groups(_sentences(*texts))


# the LCD page is git-ignored (D-014), so CI has neither copy; either copy is enough here
needs_page = pytest.mark.skipif(
    not (lcd.PAGE_PATH.exists() or rules_draft.LIVE_PAGE.exists()), reason="no copy of the LCD page"
)


@needs_page
def test_the_pinned_policy_groups_follow_the_rule():
    _, us, _, _ = f1.policy()
    val = [u for u in us if u.section == f1.VALIDATION_SECTION]
    assert all(u.group in f1.GROUPS for u in val)
    by = {g: [u.text for u in val if u.group == g] for g in f1.GROUPS}
    assert by[3][0].startswith("Lumbar MRI abnormalities alone")
    assert by[3][-1].startswith("The contractor may request medical records")
    assert by[4][0] == "Utilization Guidelines" and by[4][-1].startswith("Payment will be allowed")
    assert all(u.group == "test" for u in us if u.section == f1.TEST_SECTION)


def test_the_label_rule_is_card_f1s_half_the_union():
    u = _unit(100, 200)
    assert f1.label(u, [_leaf(100, 200, "judgment")]) == "judgment"
    # shared 100 of a union of 200: exactly half, which counts
    assert f1.label(u, [_leaf(100, 300)]) == "objective"
    # shared 100 of a union of 201: less than half
    assert f1.label(u, [_leaf(100, 301)]) == f1.NONE
    assert f1.label(u, [_leaf(500, 600)]) == f1.NONE
    # the leaf it overlaps most decides
    assert f1.label(u, [_leaf(150, 210, "temporal"), _leaf(90, 200, "judgment")]) == "judgment"


def _lines(text, section):
    out, start = [], 0
    for part in text.split("\n"):
        if part.strip():
            out.append(SimpleNamespace(start=start, end=start + len(part),
                                       source={"section": section}))  # fmt: skip
        start += len(part) + 1
    return out


def test_units_split_sentences_and_mark_lists_leads_and_headings():
    text = ("Indications\nImaging is covered when:\nPain lasts six weeks.\nA red flag is present."
            "\n\nThe order must be signed. It must be dated.")  # fmt: skip
    us = f1.units(text, _lines(text, f1.TEST_SECTION), RULES)
    assert [u.text for u in us] == ["Indications", "Imaging is covered when:",
                                    "Pain lasts six weeks.", "A red flag is present.",
                                    "The order must be signed.", "It must be dated."]  # fmt: skip
    assert [u.heading for u in us] == [True, False, False, False, False, False]
    assert [u.lead_in for u in us] == [False, True, False, False, False, False]
    assert [u.list_item for u in us] == [False, False, True, True, False, False]  # blank ends it
    assert [u.index for u in us][-2:] == [0, 1]
    assert all(text[u.start : u.end] == u.text for u in us)
    assert {u.group for u in us} == {"test"}


def test_cue_features_count_judgment_modal_and_time_words():
    u = _unit(0, 10, text="A reasonable trial must last at least four weeks.")
    row = dict(zip(f1.DENSE, f1.dense(u), strict=True))
    assert row["judgment"] == 1 and row["modal"] == 1 and row["time"] == 1
    assert row["dur_any"] == 1 and row["section:associated"] == 1


def _validation():
    texts = {
        3: ["The record must support a treatment change.", "Findings alone do not validate it.",
            "Prior treatment must be documented."],
        4: ["Normally one MRI is sufficient.", "A second MRI may be allowed if needed."],
        5: ["An order is required for each test.", "Records are available upon request.",
            "The order must be signed and dated."],
    }  # fmt: skip
    gold = {3: ["objective", f1.NONE, "objective"], 4: ["objective", "judgment"],
            5: ["objective", f1.NONE, f1.NONE]}  # fmt: skip
    us, labels, pos = [], [], 0
    for g, ts in texts.items():
        for t, y in zip(ts, gold[g], strict=True):
            us.append(_unit(pos, pos + len(t), g, t))
            labels.append(y)
            pos += len(t) + 1
    ref = [_leaf(u.start, u.end, y) for u, y in zip(us, labels, strict=True) if y != f1.NONE]
    return us, labels, ref


def test_the_trials_run_the_grid_by_grouped_cross_validation_and_are_deterministic():
    us, labels, ref = _validation()
    obj, record = f1.trials(us, labels, ref, RULES)
    assert len(record["runs"]) == 12
    assert {r["point"] for r in record["runs"]} == {
        f1.point_name(c, w, n) for c in f1.CS for w in f1.CLASS_WEIGHTS for n in f1.NGRAMS
    }
    assert record["chosen"] == record["ranking"][0] == obj["point"]
    assert all(len(r["out_of_fold"]) == len(us) for r in record["runs"])
    again, _ = f1.trials(us, labels, ref, RULES)
    assert again == obj


def test_the_order_puts_dangerous_typing_first_then_matches_then_spurious():
    def run(dangerous, matched, spurious, f1score, c=1.0):
        return {"validation": {"dangerous_typing": [0] * dangerous, "clause_and_type": matched,
                               "spurious": [0] * spurious},
                "sentence_macro_f1": f1score,
                "config": {"C": c, "class_weight": None, "ngrams": 1}}  # fmt: skip

    assert f1.key(run(0, 1, 5, 0.1)) < f1.key(run(1, 5, 0, 0.9))
    assert f1.key(run(0, 3, 5, 0.1)) < f1.key(run(0, 2, 0, 0.9))
    assert f1.key(run(0, 3, 1, 0.1)) < f1.key(run(0, 3, 2, 0.9))
    assert f1.key(run(0, 3, 1, 0.5, c=10.0)) < f1.key(run(0, 3, 1, 0.4))
    assert f1.key(run(0, 3, 1, 0.5, c=0.1)) < f1.key(run(0, 3, 1, 0.5, c=1.0))


def test_a_wrong_model_file_is_refused(tmp_path):
    p = tmp_path / "m.json"
    p.write_text('{"version": "other"}')
    with pytest.raises(ValueError, match="not classical-f1-v1"):
        f1.load(p)
