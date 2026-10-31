"""Silver leaf rules for tree v0 (docs/specs/silver-labels.md, "Leaf rules"): the red-flag
groups under Track A's proposed whole-group rule, C9's coded deficit, C15's red-flag purpose,
and a JUDGMENT leaf. Built on a small tree shaped like v0 and hand-made charts."""

from datetime import date

import pytest

from policylens.labels import silver
from policylens.schemas import CriteriaTree, Criterion, CriterionType, Document, PARequest
from tests.fixtures import pipeline as fx

DAY = date(2026, 10, 30)
SRC = fx.TREE.root.policy_source
GROUPS = {"T.trauma": ("trauma", ["trauma_osteoporosis"]),
          "T.cancer": ("cancer_infection", ["cancer", "infection", "weight_loss_night"]),
          "T.neuro": ("neurologic", ["neuro_deficit", "cauda_equina"])}  # fmt: skip


def _leaf(cid, ctype=CriterionType.OBJECTIVE):
    return Criterion(id=cid, text=SRC.quote, policy_source=SRC, operator="LEAF", type=ctype,
                     claim=f"claim {cid}")  # fmt: skip


def _tree():
    rf = Criterion(id="T.red_flag", text=SRC.quote, policy_source=SRC, operator="OR", type=None,
                   claim=None, children=[_leaf(c) for c in GROUPS])  # fmt: skip
    root = Criterion(id="T.root", text=SRC.quote, policy_source=SRC, operator="AND", type=None,
                     claim=None, children=[rf, _leaf("T.findings"), _leaf("T.aggressive"),
                                           _leaf("T.repeat", CriterionType.JUDGMENT)])  # fmt: skip
    return CriteriaTree.model_validate(
        fx.TREE.model_copy(update={"root": root, "signoffs": []}).model_dump()
    )


MAP = {
    "tree_version": "v0",
    "leaves": {
        **{c: {"concept": "RF", "rule": "red_flag_group", "group": g, "red_flags": f}
           for c, (g, f) in GROUPS.items()},
        "T.findings": {"concept": "EXAM", "rule": "stated_deficit"},
        "T.aggressive": {"concept": "TX", "rule": "red_flag_purpose"},
        "T.repeat": {"concept": "IMG", "rule": "none"},
    },
    "templates": {"NM-RF-02": "T.trauma", "NM-RF-03": "T.neuro"},
}  # fmt: skip


def _case(note: str, record_lines=(), order="Clinical question: Assess for disc herniation."):
    cid = "lbp-rules00001"
    docs = [Document.build(kind="note", owner_id=f"{cid}-note-visit", text=note + "\n",
                           source="pcp_visit", case_id=cid),
            Document.build(kind="note", owner_id=f"{cid}-order", text=order + "\n",
                           source="imaging_order", case_id=cid)]  # fmt: skip
    for i, line in enumerate(record_lines):
        docs.append(Document.build(kind="fhir_resource", owner_id=f"{cid}-Condition-{i}",
                                   text=line + "\n", source="Condition", case_id=cid,
                                   renderer_version="2"))  # fmt: skip
    return PARequest(case_id=cid, patient_id="p-rules", pool="silver", split="dev",
                     procedure="lumbar_spine_mri", requested_on=DAY, documents=docs,
                     generator={"model": "m", "prompt_version": "notes-v6"})  # fmt: skip


def _p(case, quote, concept, role, injection="NONE", template=None):
    for d in case.documents:
        if quote in d.text:
            s = d.text.index(quote)
            return {"concept": concept, "item": "P", "role": role, "injection": injection,
                    "template_id": template, "document_id": d.document_id, "start_char": s,
                    "end_char": s + len(quote), "quote": quote}  # fmt: skip
    raise AssertionError(quote)


def _record(case, planted, status, flags=()):
    full = {"RF": "NOT_DOCUMENTED", "CONS": "MET", "TX": "NOT_DOCUMENTED", "ORD": "MET",
            "EXAM": "NOT_DOCUMENTED", "IMG": "MET", "PURPOSE": "MET", **status}  # fmt: skip
    return {"case_id": case.case_id, "planted": planted, "status": full,
            "facts": {"red_flags": list(flags)}, "generated_on": DAY.isoformat(),
            "generator": {"model": "m", "prompt_version": "notes-v6", "seed": "1"}}  # fmt: skip


def _labels(case, rec):
    tree = _tree()
    ms, labels = silver.build([rec], [case], tree, silver.load_map(MAP, tree),
                              templates=silver.load_templates(MAP))  # fmt: skip
    return ms[0], {x.criterion_id: x for x in labels}


def _ev(label):
    return sorted((e.span.quote, e.stance, e.support) for e in label.evidence)


def test_a_whole_list_denial_refutes_every_group():
    case = _case("Seen for back pain. No red flag symptoms. Pain worse with sitting.")
    rec = _record(case, [_p(case, "No red flag symptoms.", "RF", "REFUTING", "NEGATION")],
                  {"RF": "NOT_MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    for c in GROUPS:
        assert labels[c].status == "NOT_MET"
        assert _ev(labels[c]) == [("No red flag symptoms.", "REFUTES", "ENTAILED")]


def test_a_partial_denial_leaves_its_group_not_documented():
    quote = "Denies saddle anesthesia and any bowel or bladder changes."
    case = _case(f"Seen for back pain. {quote} Strength and reflexes are intact.")
    rec = _record(case, [_p(case, quote, "RF", "REFUTING", "NEGATION"),
                         _p(case, "Strength and reflexes are intact.", "RF", "REFUTING")],
                  {"RF": "NOT_MET"})  # fmt: skip
    m, labels = _labels(case, rec)
    neuro = labels["T.neuro"]
    assert neuro.status == "NOT_DOCUMENTED"  # never NOT_MET (D-002), never MET
    assert {(e.stance, e.support) for e in neuro.evidence} == {("REFUTES", "NOT_ENTAILED")}
    assert len(neuro.evidence) == 2
    assert labels["T.trauma"].status == labels["T.cancer"].status == "NOT_DOCUMENTED"
    assert labels["T.trauma"].evidence == labels["T.cancer"].evidence == []
    # the manifest never carries a span that would settle a NOT_DOCUMENTED leaf
    assert next(c for c in m.criteria if c.criterion_id == "T.neuro").planted == []


def test_a_red_flag_meets_its_own_group_only():
    line = "Condition: Numbness of saddle area (SNOMED 449813001)."
    case = _case("New saddle numbness since yesterday.", record_lines=[line],
                 order="Clinical question: Rule out cauda equina compression.")  # fmt: skip
    rec = _record(case, [_p(case, line, "RF", "SUPPORTING"),
                         _p(case, "New saddle numbness since yesterday.", "RF", "SUPPORTING"),
                         _p(case, "Clinical question: Rule out cauda equina compression.",
                            "PURPOSE", "SUPPORTING")],
                  {"RF": "MET"}, flags=["cauda_equina"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "MET" and len(labels["T.neuro"].evidence) == 2
    assert labels["T.trauma"].status == labels["T.cancer"].status == "NOT_DOCUMENTED"
    # C15 on a red-flag case: the MRI isn't for uncomplicated disc disease
    assert labels["T.aggressive"].status == "MET"
    assert _ev(labels["T.aggressive"])[0][1:] == ("SUPPORTS", "ENTAILED")


def test_a_near_miss_goes_to_its_templates_leaf_only():
    quote = "He tripped on a step last spring; films were negative."
    case = _case(f"Seen for back pain. {quote}")
    rec = _record(case, [_p(case, quote, "RF", "NEAR_MISS", "NEAR_MISS", "NM-RF-02")],
                  {"RF": "NOT_DOCUMENTED"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert _ev(labels["T.trauma"]) == [(quote, "SUPPORTS", "NOT_ENTAILED")]
    assert labels["T.trauma"].status == "NOT_DOCUMENTED"
    assert labels["T.neuro"].evidence == []
    rec["planted"][0]["template_id"] = "NM-RF-13"
    with pytest.raises(silver.SilverError, match="NM-RF-13 has no leaf"):
        _labels(case, rec)


def test_a_refuting_near_miss_never_settles_its_group():
    quote = "She lost weight on purpose after starting a diet."
    case = _case(f"Seen for back pain. {quote}")
    rec = _record(case, [_p(case, quote, "RF", "REFUTING", "NEAR_MISS", "NM-RF-02")],
                  {"RF": "NOT_MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.trauma"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.trauma"]) == [(quote, "SUPPORTS", "NOT_ENTAILED")]


NO_EXAM = {"RF": "MET", "EXAM": "NOT_DOCUMENTED", "PURPOSE": "NOT_DOCUMENTED"}


def test_a_coded_deficit_documents_the_findings_when_the_exam_is_silent():
    line = "Condition: Weakness of muscle of lower limb (SNOMED 1137412000)."
    case = _case("He notes weakness in his leg.", record_lines=[line])
    planted = [_p(case, line, "RF", "SUPPORTING"),
               _p(case, "He notes weakness in his leg.", "RF", "SUPPORTING")]  # fmt: skip
    rec = _record(case, planted, NO_EXAM, ["neuro_deficit"])
    _, labels = _labels(case, rec)
    assert labels["T.findings"].status == "MET"
    assert _ev(labels["T.findings"]) == [(line, "SUPPORTS", "ENTAILED")]  # the coded line only
    rec = _record(case, planted, NO_EXAM, ["cancer"])
    _, labels = _labels(case, rec)
    assert labels["T.findings"].status == "NOT_DOCUMENTED"


def test_c15_follows_tx_without_a_red_flag():
    q = "Clinical question: Assess for disc herniation."
    case = _case("Patient declines surgery and injections.", order=q)
    tx = _p(case, "Patient declines surgery and injections.", "TX", "REFUTING")
    rec = _record(case, [tx, _p(case, q, "PURPOSE", "SUPPORTING")], {"TX": "NOT_MET"})
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_MET"  # both halves refuted
    assert {(s, sup) for _, s, sup in _ev(labels["T.aggressive"])} == {("REFUTES", "ENTAILED")}
    rec = _record(case, [_p(case, q, "PURPOSE", "SUPPORTING")], {"TX": "NOT_DOCUMENTED"})
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_DOCUMENTED"
    assert labels["T.aggressive"].evidence == []


def test_c15_is_not_documented_when_the_chart_never_says_what_the_mri_is_for():
    # Criteria draft, decision 6: treatment ruled out refutes only C15's second half.
    cancer = "Condition: Malignant neoplasm of prostate."
    case = _case("Patient declines surgery and injections.", record_lines=[cancer],
                 order="Study: MRI lumbar spine.")  # fmt: skip
    tx = _p(case, "Patient declines surgery and injections.", "TX", "REFUTING")
    rec = _record(case, [tx], {"TX": "NOT_MET", "PURPOSE": "NOT_DOCUMENTED"})
    m, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.aggressive"]) == [
        ("Patient declines surgery and injections.", "REFUTES", "NOT_ENTAILED")
    ]
    c15 = next(c for c in m.criteria if c.criterion_id == "T.aggressive")
    assert c15.planted == []  # a manifest's refuting span would settle the leaf
    # A red-flag case is outside the limitation, and keeps following TX.
    rf = _p(case, cancer, "RF", "SUPPORTING")
    rec = _record(case, [tx, rf], {"TX": "NOT_MET", "PURPOSE": "NOT_DOCUMENTED", "RF": "MET"},
                  ["cancer"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_MET"


def test_a_judgment_leaf_is_needs_judgment_with_no_planted_status():
    case = _case("Seen for back pain.")
    m, labels = _labels(case, _record(case, [], {}))
    assert labels["T.repeat"].status == "NEEDS_JUDGMENT"
    assert next(c for c in m.criteria if c.criterion_id == "T.repeat").intended_status == (
        "NOT_DOCUMENTED"
    )


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda m: m["leaves"]["T.trauma"].pop("group"), "names its red_flags and its group"),
        (lambda m: m["leaves"]["T.findings"].update(rule="guess"), "unknown rule"),
        (lambda m: m["templates"].update({"NM-RF-04": "T.findings"}), "not a red-flag group"),
        (lambda m: m["leaves"].update({"T.repeat": 3}), "concept name or an object"),
    ],
)
def test_a_bad_rule_is_refused(change, match):
    import copy

    m = copy.deepcopy(MAP)
    change(m)
    with pytest.raises(silver.SilverError, match=match):
        silver.load_map(m, _tree())


@pytest.mark.parametrize(
    ("quote", "whole"),
    [
        ("No red flag symptoms.", True),
        ("No red flags on history.", True),
        ("Denies any red flags.", True),
        ("Red flags are absent.", True),
        ("No other red flags.", True),
        ("Denies fever, saddle anesthesia, or bowel and bladder changes.", False),
        ("Negative for weight loss and night sweats.", False),
    ],
)
def test_what_counts_as_a_whole_list_denial(quote, whole):
    assert bool(silver.WHOLE_GROUP.search(quote)) is whole


def test_the_committed_map_covers_every_red_flag_template_and_type():
    import json

    from policylens import config
    from policylens.data.notes import templates as tpl
    from policylens.data.synthea import build_modules as bm

    m = json.loads((config.MANIFESTS_DIR / "concept_map.v0.json").read_text(encoding="utf-8"))
    nm_rf = {t for t in tpl.BY_ID if t.startswith("NM-RF-")}
    assert set(m["templates"]) == nm_rf
    groups = [e for e in m["leaves"].values()
              if isinstance(e, dict) and e.get("rule") == "red_flag_group"]  # fmt: skip
    types = [t for g in groups for t in g["red_flags"]]
    assert sorted(types) == sorted(t for t, _ in bm.RED_FLAG_TYPES)  # each in exactly one group
    assert {g["group"] for g in groups} == set(silver.GROUP_WORDS)


@pytest.mark.parametrize(
    "line", ["Red-flag screen: none identified on history and exam.",
             "Red flags: none on history or examination.", "Red-flag symptoms and signs: none."]
)  # fmt: skip
def test_a_whole_list_chart_line_refutes_every_group(line):
    # The order no longer carries a screen line (G1), but a chart line like these still
    # refutes every group under tree v0's whole-group rule.
    partial = "Denies saddle anesthesia and any bowel or bladder changes."
    case = _case(f"Seen for back pain. {partial}", order=line)
    rec = _record(case, [_p(case, partial, "RF", "REFUTING", "NEGATION"),
                         _p(case, line, "RF", "REFUTING")], {"RF": "NOT_MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    for c in GROUPS:
        assert labels[c].status == "NOT_MET"
        assert (line, "REFUTES", "ENTAILED") in _ev(labels[c])
    # the partial denial is still evidence, but only on its own group, and never settling
    assert (partial, "REFUTES", "NOT_ENTAILED") in _ev(labels["T.neuro"])
    assert all(q != partial for q, _, _ in _ev(labels["T.trauma"]))
