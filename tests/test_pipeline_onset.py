"""D-043: a temporal leaf's passages also hold a recent onset record, so it can be cited."""

from policylens.pipeline import with_onset_records
from tests.fixtures import pipeline as fx
from tests.verify.test_temporal import condition


def test_a_temporal_leaf_also_sees_a_recent_onset_record_once():
    recent = condition("Low back pain", "2026-09-20")  # 11 days before the fixtures' request
    old = condition("Sciatica", "2026-01-05")
    base = fx.cases()[0]
    case = base.model_copy(update={"documents": [*base.documents, recent, old]})
    out = with_onset_records({}, case, fx.TREE)
    [hit] = out[fx.CONSERVATIVE]
    assert hit.chunk.document_id == recent.document_id and "Onset: 2026-09-20." in hit.chunk.text
    assert set(out) == {fx.CONSERVATIVE}  # only temporal leaves get it
    assert len(with_onset_records(out, case, fx.TREE)[fx.CONSERVATIVE]) == 1  # never twice


def test_without_a_recent_onset_the_passages_are_unchanged():
    hits = {fx.CONSERVATIVE: []}
    assert with_onset_records(hits, fx.cases()[0], fx.TREE) is hits
