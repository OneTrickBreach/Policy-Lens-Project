"""Small valid objects to build tests from. Each test breaks exactly one thing."""

from datetime import date, datetime

from policylens.schemas import (
    ConfidenceComponents,
    CriteriaTree,
    Criterion,
    CriterionResult,
    CriterionType,
    Decision,
    Document,
    Evidence,
    Provenance,
    SourceSpan,
)

POLICY_TEXT = (
    "Imaging is indicated for red flags. Without red flags, imaging is covered after a "
    "reasonable trial of conservative management lasting at least four weeks."
)
NOTE_TEXT = "Patient completed six weeks of physical therapy.\nDenies saddle anesthesia."


def policy_doc() -> Document:
    return Document.build(
        kind="policy", owner_id="lcd-l34220-v40", text=POLICY_TEXT, source="https://cms.gov/x"
    )


def note_doc(case_id: str = "case-0001", text: str = NOTE_TEXT) -> Document:
    return Document.build(
        kind="note", owner_id=case_id, text=text, source="pcp_visit", case_id=case_id
    )


def policy_span(quote: str) -> SourceSpan:
    doc = policy_doc()
    start = doc.text.index(quote)
    return doc.span(start, start + len(quote))


def leaf(
    cid: str, quote: str, ctype=CriterionType.OBJECTIVE, claim="The claim holds."
) -> Criterion:
    return Criterion(
        id=cid,
        text=quote,
        policy_source=policy_span(quote),
        operator="LEAF",
        type=ctype,
        claim=claim,
    )


def tree(**overrides) -> CriteriaTree:
    root = Criterion(
        id="C0.root",
        text=POLICY_TEXT[:35],
        policy_source=policy_span(POLICY_TEXT[:35]),
        operator="OR",
        type=None,
        claim=None,
        children=[
            leaf("C1.red_flag", "red flags"),
            leaf("C2.conservative", "at least four weeks", CriterionType.TEMPORAL),
        ],
    )
    fields = dict(
        tree_version="v0",
        policy_id="LCD L34220",
        policy_version="40",
        retrieved_on=date(2026, 10, 28),
        policy_document_id=policy_doc().document_id,
        root=root,
        signoffs=[],
    )
    return CriteriaTree(**(fields | overrides))


def evidence(
    cid: str = "C2.conservative",
    stance: str = "SUPPORTS",
    verified: bool = True,
    verdict: str = "ENTAILED",
    score: float | None = 0.93,
) -> Evidence:
    doc = note_doc()
    return Evidence(
        criterion_id=cid,
        span=doc.span(0, 48),
        stance=stance,
        span_verified=verified,
        support_verdict=verdict,
        support_score=None if verdict == "UNCHECKED" else score,
        verifier=None if verdict == "UNCHECKED" else "deberta-v3-large-nli",
    )


def result(status: str = "MET", ev=None, cid: str = "C2.conservative") -> CriterionResult:
    return CriterionResult(
        criterion_id=cid, status=status, evidence=[evidence(cid)] if ev is None else ev
    )


def decision(outcome: str = "AUTO_APPROVE", results=None, missing=None) -> Decision:
    return Decision(
        case_id="case-0001",
        outcome=outcome,
        criterion_results=[result()] if results is None else results,
        confidence=0.9,
        confidence_components=ConfidenceComponents(
            typed_fraction=1.0,
            retrieval_agreement=0.8,
            self_consistency=1.0,
            all_spans_verified=True,
            min_support_score=0.93,
        ),
        missing_documentation=missing or [],
        provenance=Provenance(
            schema_version="1.0.0",
            tree_version="v1",
            tree_sha256="a" * 64,
            git_sha="61f5210",
            models={"extraction": "nvidia/nemotron"},
            prompt_versions={"extraction": "v1"},
            created_at=datetime(2026, 10, 28, 12, 0),
        ),
    )
