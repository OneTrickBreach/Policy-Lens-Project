"""D-043: code cites a recent episode onset as refuting a temporal leaf (pipeline-v2)."""

from policylens.pipeline import onset_citations
from policylens.verify.span import verify_candidate
from tests.fixtures import pipeline as fx
from tests.verify.test_temporal import condition


def test_a_recent_onset_line_is_cited_against_each_temporal_leaf_and_passes_stage_1():
    recent = condition("Low back pain", "2026-09-20")  # 11 days before the fixtures' request
    old = condition("Sciatica", "2026-01-05")
    base = fx.cases()[0]
    case = base.model_copy(update={"documents": [*base.documents, recent, old]})
    [c] = onset_citations(case, fx.TREE)
    # The whole record, as silver quotes it, so the quote names whose onset it is.
    record = "Condition: Low back pain (SNOMED 279039007).\nOnset: 2026-09-20."
    assert (c.criterion_id, c.stance, c.quote) == (fx.CONSERVATIVE, "REFUTES", record)
    assert c.document_id == recent.document_id
    docs = {d.document_id: d for d in case.documents}
    assert verify_candidate(c, docs, set()).span_verified  # verbatim at its offsets


def test_without_a_recent_onset_nothing_is_cited():
    assert onset_citations(fx.cases()[0], fx.TREE) == []
