"""The retrieval ablation and recall@k, on the fixtures with fake models."""

import json
from datetime import UTC, datetime

import pytest

from policylens.eval import ablation, metrics
from policylens.eval.runner import Inputs
from policylens.retrieval import Chunk, Hit
from policylens.retrieval.dense import EmbeddingCache
from policylens.retrieval.hybrid import MODES, HybridRetriever
from tests.fixtures import pipeline as fx
from tests.retrieval.test_dense import FakeEmbedder
from tests.retrieval.test_hybrid import WordOverlap

NOW = datetime(2026, 10, 29, 3, 0, tzinfo=UTC)


@pytest.fixture
def files(tmp_path):
    return fx.write(tmp_path / "fixtures")


def retriever(tmp_path, k=5):
    return HybridRetriever(FakeEmbedder(), WordOverlap(), k=k, cache=EmbeddingCache(tmp_path))


def test_every_mode_is_scored_per_criterion_with_intervals(files, tmp_path):
    inputs = Inputs(tree=files["tree"], cases=[files["cases"]], red_flags=(),
                    labels={"gold": files["gold"]})  # fmt: skip
    out = ablation.run(inputs, retriever(tmp_path / "e"), name="abl", out_root=tmp_path,
                       commit="abc1234", now=NOW)  # fmt: skip
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    gold = result["recall_at_k"]["gold"]
    assert set(gold) == set(MODES)
    for per_criterion in gold.values():
        assert per_criterion["overall"]["n"] == 18
        assert 0 <= per_criterion["overall"]["low"] <= per_criterion["overall"]["high"] <= 1
    assert 0 <= result["bm25_dense_agreement_mean"] <= 1
    config = json.loads((out / "config.json").read_text(encoding="utf-8"))
    assert config["modes"] == list(MODES) and config["k"] == 5


def test_recall_at_k_counts_a_gold_span_inside_a_retrieved_chunk():
    case = fx.cases()[0]
    doc = case.documents[0]
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    everything = Hit(Chunk(doc.document_id, 0, len(doc.text), doc.text), 1.0)
    full = {case.case_id: {g.criterion_id: [everything] for g in labels}}
    assert metrics.retrieval_recall(full, labels, [case])["overall"].point == 1.0
    nothing = {case.case_id: {}}
    assert metrics.retrieval_recall(nothing, labels, [case])["overall"].successes == 0


def test_a_labeled_case_with_no_retrieval_is_an_error():
    case = fx.cases()[0]
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    with pytest.raises(ValueError, match="no retrieval"):
        metrics.retrieval_recall({}, labels, [case])


def test_the_ablation_refuses_holdout_outputs_and_unknown_modes(files, tmp_path):
    inputs = Inputs(tree=files["tree"], cases=[files["cases"]], red_flags=(),
                    labels={"gold": files["gold"]})  # fmt: skip
    with pytest.raises(PermissionError):
        ablation.run(inputs, retriever(tmp_path), name="x", out_root=tmp_path / "holdout",
                     commit="a" * 7, now=NOW)  # fmt: skip
    with pytest.raises(ValueError, match="unknown retrieval modes"):
        ablation.run(inputs, retriever(tmp_path), name="x", modes=["bm42"], out_root=tmp_path,
                     commit="a" * 7, now=NOW)  # fmt: skip
