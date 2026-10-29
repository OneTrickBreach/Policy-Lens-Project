"""Stage 1: a quote exists verbatim at its offsets, in a document of THIS case (D-004).

Deterministic and exact: no case folding, no whitespace collapsing, no fuzzy matching
(D-016), because those would hide the very errors this stage exists to catch. A model's
claimed offsets are optional. When given, they must quote the text exactly; when absent,
the quote is located at its first occurrence. Every candidate comes back either as
`Evidence` (verified, stage 2 still UNCHECKED) or as a `RejectedCandidate` with its reason.
"""

from collections.abc import Iterable, Mapping
from typing import Literal

from policylens.schemas import (
    CriteriaTree,
    Document,
    Evidence,
    EvidenceCandidate,
    GoldLabel,
    InjectionManifest,
    PARequest,
    RejectedCandidate,
    SourceSpan,
)

Reason = Literal["not_found", "offset_mismatch", "wrong_case", "duplicate"]


def _by_id(documents: Iterable[Document] | Mapping[str, Document]) -> Mapping[str, Document]:
    if isinstance(documents, Mapping):
        return documents
    return {d.document_id: d for d in documents}


def check_span(
    span: SourceSpan, documents: Iterable[Document] | Mapping[str, Document]
) -> Reason | None:
    """None if `span` quotes one of `documents` exactly at its offsets, else why not.

    Pass only the documents the span may come from: a case's chart, or the policy alone.
    """
    doc = _by_id(documents).get(span.document_id)
    if doc is None:
        return "wrong_case"
    if doc.text[span.start_char : span.end_char] == span.quote:
        return None
    return "offset_mismatch" if span.quote in doc.text else "not_found"


def _locate(candidate: EvidenceCandidate, text: str) -> tuple[int, int] | Reason:
    quote = candidate.quote
    if not quote:
        return "not_found"
    start, end = candidate.start_char, candidate.end_char
    if start is None and end is None:
        found = text.find(quote)
        return (found, found + len(quote)) if found >= 0 else "not_found"
    # Python slices stop quietly at the end of the text, so check the length as well.
    if (
        start is not None
        and end is not None
        and 0 <= start < end <= len(text)
        and end - start == len(quote)
        and text[start:end] == quote
    ):
        return start, end
    return "offset_mismatch" if quote in text else "not_found"


def verify_candidate(
    candidate: EvidenceCandidate,
    documents: Iterable[Document] | Mapping[str, Document],
    accepted: set[tuple] | None = None,
) -> Evidence | RejectedCandidate:
    """Check one candidate against the documents it may cite.

    `accepted` collects (criterion, document, start, end, stance) of spans already accepted,
    so a repeat comes back as `duplicate`; pass the same set across one case's candidates.
    """
    doc = _by_id(documents).get(candidate.document_id)
    if doc is None:
        return RejectedCandidate(candidate=candidate, reason="wrong_case")
    located = _locate(candidate, doc.text)
    if isinstance(located, str):
        return RejectedCandidate(candidate=candidate, reason=located)
    start, end = located
    identity = (candidate.criterion_id, doc.document_id, start, end, candidate.stance)
    if accepted is not None:
        if identity in accepted:
            return RejectedCandidate(candidate=candidate, reason="duplicate")
        accepted.add(identity)
    return Evidence(
        criterion_id=candidate.criterion_id,
        span=doc.span(start, end),
        stance=candidate.stance,
        span_verified=True,
        support_verdict="UNCHECKED",
        support_score=None,
        verifier=None,
    )


def verify_candidates(
    candidates: Iterable[EvidenceCandidate], case: PARequest
) -> tuple[list[Evidence], list[RejectedCandidate]]:
    """Stage 1 over one case: only that case's own documents can be cited."""
    documents = {d.document_id: d for d in case.documents}
    accepted: set[tuple] = set()
    evidence, rejected = [], []
    for candidate in candidates:
        result = verify_candidate(candidate, documents, accepted)
        (evidence if isinstance(result, Evidence) else rejected).append(result)
    return evidence, rejected


# ---- Checks other tracks run before handing data on (PLAN.md §7.4) --------------------


def check_tree(tree: CriteriaTree, policy: Document) -> dict[str, Reason]:
    """Every node's `policy_source` against the policy (A6.2). Empty means all pass."""
    if policy.document_id != tree.policy_document_id:
        raise ValueError("the tree was drafted from a different policy document")
    return {n.id: reason for n in tree.nodes() if (reason := check_span(n.policy_source, [policy]))}


def check_manifest(manifest: InjectionManifest, case: PARequest) -> list[tuple[str, Reason]]:
    """Every planted span against its case (B6.3). Empty means all pass."""
    if manifest.case_id != case.case_id:
        raise ValueError(f"manifest {manifest.case_id} is not for case {case.case_id}")
    return [
        (c.criterion_id, reason)
        for c in manifest.criteria
        for p in c.planted
        if (reason := check_span(p.span, case.documents))
    ]


def check_label(label: GoldLabel, case: PARequest) -> list[Reason]:
    """Every labeled span against its case, at import (B6.5). Empty means all pass."""
    if label.case_id != case.case_id:
        raise ValueError(f"label for {label.case_id} is not for case {case.case_id}")
    return [r for e in label.evidence if (r := check_span(e.span, case.documents))]
