"""PARequest, InjectionManifest and GoldLabel rules (PLAN.md §7.2, §9.3, D-007)."""

from datetime import date

import pytest
from pydantic import ValidationError

from policylens.schemas import (
    GoldLabel,
    InjectionManifest,
    LabeledSpan,
    ManifestCriterion,
    PARequest,
    PlantedSpan,
)
from tests.schemas.factories import note_doc, policy_doc


def case(**overrides) -> PARequest:
    fields = dict(
        case_id="case-0001",
        patient_id="patient-0001",
        pool="gold",
        split="dev",
        procedure="lumbar_spine_mri",
        requested_on=date(2026, 9, 30),
        documents=[note_doc()],
        generator={"model": "google/gemma", "prompt_version": "v1", "seed": "7"},
    )
    return PARequest(**(fields | overrides))


def test_a_case_holds_only_its_own_chart():
    assert case().document(note_doc().document_id).kind == "note"
    with pytest.raises(ValidationError, match="belongs to case"):
        case(documents=[note_doc(case_id="case-0002")])
    with pytest.raises(ValidationError, match="policy"):
        case(documents=[note_doc(), policy_doc()])
    with pytest.raises(ValidationError, match="unique"):
        case(documents=[note_doc(), note_doc()])
    with pytest.raises(ValidationError):
        case(documents=[])


def test_procedure_is_the_internal_code_only():
    with pytest.raises(ValidationError):
        case(procedure="72148")


def planted(role="SUPPORTING", injection="NONE", template_id=None) -> PlantedSpan:
    return PlantedSpan(
        span=note_doc().span(0, 48), role=role, injection=injection, template_id=template_id
    )


def test_every_near_miss_names_its_template():
    assert planted("NEAR_MISS", "NEAR_MISS", "NM-007").template_id == "NM-007"
    with pytest.raises(ValidationError, match="template_id"):
        planted("NEAR_MISS", "NEAR_MISS")
    with pytest.raises(ValidationError, match="template_id"):
        planted("REFUTING", "NEAR_MISS")


def test_manifest_has_one_entry_per_criterion():
    entry = ManifestCriterion(criterion_id="C2", intended_status="MET", planted=[planted()])
    base = dict(case_id="case-0001", generator_model="google/gemma", prompt_version="v1", seed=7)
    assert InjectionManifest(**base, criteria=[entry]).seed == 7
    with pytest.raises(ValidationError):
        InjectionManifest(**base, criteria=[entry, entry])
    with pytest.raises(ValidationError):
        ManifestCriterion(criterion_id="C2", intended_status="NEEDS_JUDGMENT", planted=[])


def label(**overrides) -> GoldLabel:
    span = LabeledSpan(span=note_doc().span(0, 48), stance="SUPPORTS", support="ENTAILED")
    fields = dict(
        case_id="case-0001",
        criterion_id="C2",
        status="MET",
        evidence=[span],
        annotator="annotator-1",
        labeled_on=date(2026, 10, 28),
    )
    return GoldLabel(**(fields | overrides))


def test_gold_labels_are_criterion_level_only():
    assert label().status == "MET"
    with pytest.raises(ValidationError):
        label(outcome="AUTO_APPROVE")  # no case-level field (D-007)


def test_adjudication_names_the_adjudicator():
    assert label(adjudicated=True, adjudicator="team").adjudicated
    with pytest.raises(ValidationError):
        label(adjudicated=True)
    with pytest.raises(ValidationError):
        label(adjudicator="team")
