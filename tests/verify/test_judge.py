"""Stage 2's Inkling judge (D-041). Fake clients: no network, no credit spent."""

import json
import re

import httpx
import pytest

from policylens.llm import (
    CacheMiss,
    LLMError,
    LLMResponse,
    OpenRouterClient,
    SpendLimitError,
    TruncatedError,
    models,
    spend,
)
from policylens.llm.cache import DiskCache
from policylens.verify import judge as J
from policylens.verify.support import premise_for
from tests.fixtures import pipeline as fx
from tests.llm.test_client import FAKE_KEY, Server, completion
from tests.verify.test_support import evidence

_ITEM = re.compile(r"^Item (\d+)\nClaim: [^\n]*\nPassage: (.*?)(?=\n\nItem |\n?\Z)", re.S | re.M)


def label(passage: str) -> str:
    """ENTAILS when the passage mentions "weeks", CONTRADICTS on "Denies", else NEITHER."""
    return "ENTAILS" if "weeks" in passage else "CONTRADICTS" if "Denies" in passage else "NEITHER"


def answer(messages) -> str:
    items = _ITEM.findall(messages[-1]["content"])
    return json.dumps({"verdicts": [{"item": int(n), "label": label(p)} for n, p in items]})


class FakeClient:
    """Answers by `answer()`. Each item of `script` sets one answer, in order: a string is
    sent as the text, an exception is raised, and None answers as usual."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def generate(self, messages, **kwargs):
        self.calls.append({"messages": messages, **kwargs})
        item = self.script.pop(0) if self.script else None
        item = answer(messages) if item is None else item
        if isinstance(item, Exception):
            raise item
        return LLMResponse(text=item, model=models.JUDGE, model_served=models.JUDGE,
                           provider="DeepInfra", finish_reason="stop", usage={}, key="k",
                           cached=False)  # fmt: skip


def case(case_id):
    return next(c for c in fx.cases() if c.case_id == case_id)


def three(c):
    return [
        evidence(c, "Eight weeks of home exercise", fx.CONSERVATIVE, "SUPPORTS"),
        evidence(c, "Denies saddle anesthesia", fx.RED, "REFUTES"),
        evidence(c, "Pain shoots down the left leg", fx.RADICULAR, "SUPPORTS", verified=False),
    ]


def test_every_sample_agreeing_gives_a_full_score_and_unverified_spans_stay_unchecked():
    c = case("fx-03-negated-red-flag")
    client = FakeClient()
    out = J.verify_support_judge(three(c), fx.TREE, c, client=client)
    assert [e.support_verdict for e in out.evidence] == ["ENTAILED", "ENTAILED", "UNCHECKED"]
    assert [e.support_score for e in out.evidence[:2]] == [1.0, 1.0]
    assert out.evidence[0].verifier == f"{models.JUDGE}@judge-v0:n=3"
    assert out.evidence[2].verifier is None and out.failed is None
    assert len(client.calls) == 3 and len(out.items) == 2  # one call per sample, every pair


def test_the_prompt_holds_only_the_claims_and_passages_never_a_stance():
    c = case("fx-03-negated-red-flag")
    client = FakeClient()
    ev = three(c)
    J.verify_support_judge(ev, fx.TREE, c, client=client, n=1)
    [call] = client.calls
    system, user = (m["content"] for m in call["messages"])
    assert system == J.SYSTEM
    for word in ("SUPPORTS", "REFUTES", "stance"):
        assert word not in user and word not in system
    # Nothing but each pair (D-041): no policy wording, rubric or guideline text.
    doc = c.documents[0]
    assert user == "\n\n".join(
        f"Item {i}\nClaim: {fx.TREE.node(e.criterion_id).claim}\n"
        f"Passage: {premise_for(e.span, doc)}"
        for i, e in enumerate(ev[:2], start=1)
    ) + "\n"  # fmt: skip


def test_samples_are_drawn_as_extraction_draws_them_and_every_call_is_bounded():
    c = case("fx-03-negated-red-flag")
    client = FakeClient()
    J.verify_support_judge(three(c), fx.TREE, c, client=client)
    assert [(k["sample_index"], k["temperature"], k["seed"]) for k in client.calls] == [
        (0, None, None), (1, 0.7, 1), (2, 0.7, 2)
    ]  # fmt: skip
    for k in client.calls:
        assert k["role"] == "judge" and k["allow_paid"] is True
        assert k["max_tokens"] == J.MAX_TOKENS and k["reasoning"] == J.REASONING
        assert k["prompt_version"] == "judge-v0"
        assert k["document_hashes"] == [d.sha256 for d in c.documents]


def test_one_span_cited_twice_for_one_criterion_is_one_item_judged_by_each_stance():
    c = case("fx-03-negated-red-flag")
    quote = "Eight weeks of home exercise"
    ev = [evidence(c, quote, fx.CONSERVATIVE, "SUPPORTS"),
          evidence(c, quote, fx.CONSERVATIVE, "REFUTES")]  # fmt: skip
    out = J.verify_support_judge(ev, fx.TREE, c, client=FakeClient(), n=1)
    assert len(out.items) == 1
    assert [e.support_verdict for e in out.evidence] == ["ENTAILED", "CONTRADICTED"]
    assert [e.support_score for e in out.evidence] == [1.0, 0.0]


@pytest.mark.parametrize(
    ("stance", "labels", "verdict", "score"),
    [
        ("SUPPORTS", ["entailment"] * 3, "ENTAILED", 1.0),
        ("SUPPORTS", ["entailment", "entailment", "neutral"], "ENTAILED", 2 / 3),
        ("SUPPORTS", ["entailment", "contradiction", "neutral"], "NOT_ENTAILED", 1 / 3),  # 1-1-1
        ("SUPPORTS", ["contradiction", "contradiction", "entailment"], "CONTRADICTED", 1 / 3),
        ("SUPPORTS", ["entailment", None, None], "NOT_ENTAILED", 1 / 3),  # failed samples
        ("REFUTES", ["contradiction"] * 3, "ENTAILED", 1.0),  # it really refutes the claim
        ("REFUTES", ["entailment", "entailment", None], "CONTRADICTED", 0.0),
        ("REFUTES", ["neutral"] * 3, "NOT_ENTAILED", 0.0),
    ],
)
def test_the_verdict_is_the_majority_and_the_score_the_share_entailed(stance, labels, verdict,
                                                                        score):  # fmt: skip
    assert J.combine(stance, labels, 3) == (verdict, pytest.approx(score))


def test_the_parser_reads_each_item_once_and_notes_what_it_reads_as_neither():
    text = "<think>hm</think>```json\n" + json.dumps({"verdicts": [
        {"item": 1, "label": "entails"},
        {"item": "2", "label": "CONTRADICTS"},
        {"item": 3, "label": "ENTAILS"}, {"item": 3, "label": "NEITHER"},
        {"item": 4, "label": "PROBABLY"},
        {"item": 5, "label": "NEITHER"}, {"item": 5, "label": "NEITHER"},
        {"item": 9, "label": "ENTAILS"},
    ]}) + "\n```"  # fmt: skip
    s = J.parse(text, 6)
    assert s.labels == {1: "entailment", 2: "contradiction", 5: "neutral"}
    assert [p.split(":")[0] for p in s.problems] == ["entry 7", "item 3", "item 4", "item 6"]


@pytest.mark.parametrize("text", ["no json here", '{"labels": []}', "[1, 2]"])
def test_an_answer_without_the_verdicts_list_is_unreadable(text):
    with pytest.raises(ValueError):
        J.parse(text, 2)


def test_an_unreadable_or_truncated_answer_is_drawn_once_more_with_a_new_seed():
    c = case("fx-03-negated-red-flag")
    client = FakeClient("not json", None, TruncatedError("cut", partial='{"verdicts": ['))
    out = J.verify_support_judge(three(c), fx.TREE, c, client=client, n=2)
    seeds = [(k["sample_index"], k["seed"]) for k in client.calls]
    assert seeds == [(0, None), (0, J.RETRY_SEED), (1, 1), (1, J.RETRY_SEED + 1)]
    assert out.samples[0].retried.startswith("unparseable answer")
    assert out.samples[1].retried.startswith("TruncatedError")
    assert all(s.failed is None for s in out.samples)


def test_another_failure_is_not_retried_and_counts_as_neither():
    c = case("fx-03-negated-red-flag")
    client = FakeClient(LLMError("provider down"))
    out = J.verify_support_judge(three(c), fx.TREE, c, client=client)
    assert len(client.calls) == 3 and out.samples[0].failed.startswith("LLMError")
    assert [e.support_score for e in out.evidence[:2]] == [pytest.approx(2 / 3)] * 2
    assert out.evidence[0].support_verdict == "ENTAILED"


def test_if_every_sample_fails_the_evidence_stays_unchecked():
    c = case("fx-03-negated-red-flag")
    ev = three(c)
    out = J.verify_support_judge(ev, fx.TREE, c, client=FakeClient(*[LLMError("down")] * 3))
    assert out.evidence == ev and out.failed == "LLMError: down"


@pytest.mark.parametrize("error", [CacheMiss("offline"), SpendLimitError("cap")])
def test_a_miss_offline_or_the_spending_cap_stops_the_run(error):
    c = case("fx-03-negated-red-flag")
    with pytest.raises(type(error)):
        J.verify_support_judge(three(c), fx.TREE, c, client=FakeClient(error))


def test_nothing_verified_means_no_call():
    c = case("fx-03-negated-red-flag")
    client = FakeClient()
    ev = three(c)[2:]
    assert J.verify_support_judge(ev, fx.TREE, c, client=client).evidence == ev
    assert J.verify_support_judge([], fx.TREE, c, client=client).evidence == []
    assert client.calls == []


def test_evidence_for_a_node_that_isnt_a_leaf_is_an_error():
    c = fx.cases()[0]
    e = evidence(c, "No red flag symptoms.", "C2.no_red_flag_path", "REFUTES")
    with pytest.raises(KeyError, match="isn't a leaf"):
        J.verify_support_judge([e], fx.TREE, c, client=FakeClient())


# ---- Through the real client: the paid guard (D-023, D-041) ------------------------------


def client_for(tmp_path, server, max_spend_usd):
    return OpenRouterClient(api_key=FAKE_KEY, cache=DiskCache(tmp_path / "llm"),
                            transport=httpx.MockTransport(server), sleep=lambda s: None,
                            offline=False, max_spend_usd=max_spend_usd,
                            budget=spend.Budget())  # fmt: skip


def test_a_judge_call_carries_the_price_ceiling_and_a_token_limit(tmp_path):
    c = case("fx-03-negated-red-flag")
    reply = json.dumps({"verdicts": [{"item": 1, "label": "ENTAILS"},
                                     {"item": 2, "label": "CONTRADICTS"}]})  # fmt: skip
    server = Server((200, completion(text=reply, model=models.JUDGE, cost=0.001)))
    client = client_for(tmp_path, server, 0.50)
    out = J.verify_support_judge(three(c), fx.TREE, c, client=client, n=1)
    body = json.loads(server.requests[0].content)
    assert body["model"] == models.JUDGE and body["max_tokens"] == J.MAX_TOKENS
    assert body["provider"]["max_price"] == {"prompt": 0.45, "completion": 1.20}
    assert body["reasoning"] == J.REASONING
    assert [e.support_verdict for e in out.evidence[:2]] == ["ENTAILED", "ENTAILED"]


def test_a_zero_cap_refuses_before_anything_is_sent(tmp_path):
    c = case("fx-03-negated-red-flag")
    server = Server((200, completion(model=models.JUDGE, cost=0.001)))
    with pytest.raises(SpendLimitError):
        J.verify_support_judge(three(c), fx.TREE, c, client=client_for(tmp_path, server, 0.0))
    assert server.requests == []
