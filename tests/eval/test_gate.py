"""The CI eval gate (C9.2): recorded outputs replay bit for bit, a changed request misses
instead of scoring stale outputs, and the gate's thresholds are PLAN.md §11.2's."""

import json
from pathlib import Path

import httpx
import numpy as np
import pytest

from policylens.eval import gate, replay
from policylens.llm import CacheMiss, spend
from policylens.llm.cache import DiskCache
from policylens.retrieval.dense import EmbeddingCache
from tests.eval.test_runner import PerCase
from tests.fixtures import pipeline as fx
from tests.llm.test_client import FAKE_KEY, completion
from tests.retrieval.test_dense import FakeEmbedder
from tests.retrieval.test_hybrid import WordOverlap
from tests.test_pipeline import GoldNLI

ROOT = Path(__file__).resolve().parents[2]


def test_replay_returns_each_recorded_output_bit_for_bit_and_refuses_the_rest(tmp_path):
    store = replay.Store(tmp_path / "models.json")
    emb = replay.RecordingEmbedder(FakeEmbedder(), store)
    vectors = emb.embed(["back pain for six weeks", "no red flags"])
    rr = replay.RecordingReranker(WordOverlap(), store)
    scores = rr.scores("pain", ["back pain", "no flags"])
    nli = replay.RecordingNLI(GoldNLI(), store)
    probs = nli.probs([("premise", "claim")])
    store.save()

    back = replay.Store(tmp_path / "models.json")
    assert np.array_equal(replay.ReplayEmbedder(back).embed(["no red flags"]), vectors[1:])
    assert replay.ReplayReranker(back).scores("pain", ["no flags", "back pain"]) == scores[::-1]
    assert replay.ReplayNLI(back).probs([("premise", "claim")]) == probs
    assert replay.ReplayEmbedder(back).name == "fake-v1"
    with pytest.raises(replay.ReplayMiss, match="no recorded output for an embedding"):
        replay.ReplayEmbedder(back).embed(["a text nobody embedded"])
    with pytest.raises(replay.ReplayMiss):
        replay.ReplayReranker(back).scores("another query", ["back pain"])
    with pytest.raises(replay.ReplayMiss):
        replay.ReplayNLI(back).probs([("premise", "another claim")])


class Drifting:
    """A model whose answer to the same input moves a little on each call, as a GPU's does
    when the batch around it changes."""

    name = "drifting-v1"

    def __init__(self):
        self.calls = 0

    def _next(self) -> float:
        self.calls += 1
        return 0.5 + self.calls / 1000

    def embed(self, texts):
        return np.array([[self._next(), 0.0] for _ in texts], dtype=np.float32)

    def scores(self, query, texts):
        return [self._next() for _ in texts]

    def probs(self, pairs):
        return [{"entailment": self._next(), "neutral": 0.0} for _ in pairs]


def test_while_recording_a_repeated_input_gets_its_first_answer_so_the_replay_agrees(tmp_path):
    # WC12: stage 2 scored the same (premise, hypothesis) in two batches and got two floats;
    # the recording kept one, so the replay differed from the live run.
    store = replay.Store(tmp_path / "models.json")
    emb = replay.RecordingEmbedder(Drifting(), store)
    rr = replay.RecordingReranker(Drifting(), store)
    nli = replay.RecordingNLI(Drifting(), store)
    first = (emb.embed(["a"]), rr.scores("q", ["a"]), nli.probs([("p", "h")]))
    again = (emb.embed(["b", "a"]), rr.scores("q", ["b", "a"]), nli.probs([("x", "y"), ("p", "h")]))
    assert np.array_equal(again[0][1:], first[0]) and again[1][1] == first[1][0]
    assert again[2][1] == first[2][0]
    store.save()
    back = replay.Store(tmp_path / "models.json")
    assert np.array_equal(replay.ReplayEmbedder(back).embed(["b", "a"]), again[0])
    assert replay.ReplayReranker(back).scores("q", ["b", "a"]) == again[1]
    assert replay.ReplayNLI(back).probs([("x", "y"), ("p", "h")]) == again[2]


def test_the_tee_caches_copy_every_entry_the_run_reads_or_writes(tmp_path):
    primary, copy = DiskCache(tmp_path / "a"), DiskCache(tmp_path / "b")
    primary.put("k1", {"response": 1})
    tee = replay.TeeDiskCache(primary, copy)
    assert tee.get("k1") == {"response": 1} and tee.get("nope") is None
    tee.put("k2", {"response": 2})
    assert copy.get("k1") == {"response": 1} and copy.get("k2") == {"response": 2}

    a, b = EmbeddingCache(tmp_path / "ea"), EmbeddingCache(tmp_path / "eb")
    a.put("emb", "x1", np.ones((2, 3), dtype=np.float32))
    etee = replay.TeeEmbeddingCache(a, b)
    assert etee.get("emb", "x1", 2) is not None and etee.get("emb", "x2", 2) is None
    assert np.array_equal(b.get("emb", "x1", 2), np.ones((2, 3), dtype=np.float32))


def result(validity=1.0, recall=0.80, precision=0.60):
    return {"gated": {"span_validity": validity, "evidence_recall": recall,
                      "support_precision": precision}}  # fmt: skip


@pytest.mark.parametrize(
    ("now", "fails"),
    [
        (result(), []),
        (result(recall=0.77), []),  # exactly 0.03 lower is allowed
        (result(recall=0.76), ["evidence_recall fell from 0.800"]),
        (result(precision=0.50), ["support_precision fell from 0.600"]),
        (result(validity=0.99), ["span validity is 0.99"]),
        (result(validity=None), ["span validity is None"]),
        (result(recall=0.95, precision=0.99), []),  # improving never fails
    ],
)
def test_the_gate_fails_on_invalid_spans_or_a_drop_of_more_than_three_points(now, fails):
    problems = gate.compare(now, result())
    assert len(problems) == len(fails)
    assert all(p.startswith(f) for p, f in zip(problems, fails, strict=True))


def test_with_no_baseline_yet_only_span_validity_is_checked():
    assert gate.compare(result(recall=0.1), None) == []
    assert gate.compare(result(validity=0.5), None)


@pytest.fixture
def suite(tmp_path):
    files = fx.write(tmp_path / "fixtures")
    flags = files["tree"].with_name("red_flags.json")
    flags.write_text(json.dumps({"tree_version": "v0", "red_flags": list(fx.RED_FLAGS)}),
                     encoding="utf-8")  # fmt: skip
    path = tmp_path / "fast.json"
    path.write_text(json.dumps({
        "case_ids": [c.case_id for c in fx.cases()], "cases_file": str(files["cases"]),
        "labels_file": str(files["gold"]), "unblinded": [], "tree": str(files["tree"]),
        "red_flags_file": str(flags),
    }), encoding="utf-8")  # fmt: skip
    return gate.Suite.load(path)


def stub_openrouter():
    """An OpenRouter stand-in answering as a perfect extractor, counting its requests."""
    sent = []

    def handle(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content)["messages"]
        sent.append(messages)
        return httpx.Response(200, json=completion(PerCase().generate(messages).text))

    return httpx.MockTransport(handle), sent


def test_a_recording_replays_offline_exactly_and_a_changed_request_misses(suite, tmp_path):
    transport, sent = stub_openrouter()
    recorded = tmp_path / "fast"
    live = gate.record(
        suite, recorded, embedder=FakeEmbedder(), reranker=WordOverlap(), nli=GoldNLI(),
        llm_cache=DiskCache(tmp_path / "llm"), embedding_cache=EmbeddingCache(tmp_path / "e"),
        client_kwargs={"api_key": FAKE_KEY, "transport": transport, "sleep": lambda s: None,
                       "per_minute": 10_000, "budget": spend.Budget()},
    )  # fmt: skip
    assert sent and live["cases"] == len(fx.cases())
    assert live["gated"]["span_validity"] == 1.0 and live["gated"]["evidence_recall"] == 1.0
    assert {p.name for p in recorded.iterdir()} == {"models.json", "llm", "embeddings"}
    assert not recorded.with_name("fast.new").exists()

    # The replay needs no model, no key and no network, and scores the same.
    calls = len(sent)
    assert gate.measure(gate.replay_pipeline(recorded), suite) == live
    assert len(sent) == calls

    # A change to what the pipeline asks the LLM can't be answered from the recording.
    from policylens.extract import spans

    original = spans.SYSTEM
    try:
        spans.SYSTEM = original + " Be brief."
        with pytest.raises(CacheMiss):
            gate.measure(gate.replay_pipeline(recorded), suite)
    finally:
        spans.SYSTEM = original


def test_the_committed_suite_is_twenty_fixed_gold_validation_cases():
    s = gate.Suite.load()
    assert len(s.case_ids) == 20 == len(set(s.case_ids))
    rows = [json.loads(line) for line in s.cases_file.read_text(encoding="utf-8").splitlines()
            if line.strip()]  # fmt: skip
    by_id = {r["case_id"]: r for r in rows}
    assert all(by_id[c]["pool"] == "gold" and by_id[c]["split"] == "dev" for c in s.case_ids)
    gold = sorted(r["case_id"] for r in rows if r["pool"] == "gold")
    assert list(s.case_ids) == gold[::2]
    assert s.cases_file.name == "validation.jsonl" and s.unblinded == ("ishan",)


def test_before_the_settle_the_gate_takes_one_label_each_by_a_fixed_rule():
    [label] = [g for g in fx.gold() if g.criterion_id == fx.RED][:1]
    a = label.model_copy(update={"annotator": "aa", "status": "MET"})
    b = label.model_copy(update={"annotator": "bb", "status": "NOT_MET"})
    assert gate.one_label_each([b, a]) == [a]  # by name, whatever the file order
    assert gate.one_label_each([a, b], unblinded=("aa",)) == [b]  # a blind annotator first
    settled = label.model_copy(update={"annotator": "zz", "adjudicated": True,
                                       "adjudicator": "team"})  # fmt: skip
    assert gate.one_label_each([a, b, settled], unblinded=("aa",)) == [settled]
