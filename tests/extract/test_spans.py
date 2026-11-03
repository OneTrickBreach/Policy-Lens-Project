"""Span extraction: the prompt, the parser and failure handling. Fake model: no network."""

import json
import re

import pytest

from policylens.extract import spans
from policylens.extract.spans import Passage, build_messages, extract, number_passages, parse
from policylens.llm import CacheMiss, DailyLimitError, LLMError, TruncatedError
from policylens.retrieval import Chunk, Hit
from tests.fixtures import pipeline as fx


class Reply:
    def __init__(self, text):
        self.text, self.model_served, self.cached, self.usage = text, "fake", False, {}


class FakeModel:
    """Answers with a fixed text (or the next of a list, then the last), or raises a fixed
    error, and records what it was sent."""

    def __init__(self, answer="", error=None):
        self.answers = answer if isinstance(answer, list) else [answer]
        self.error, self.calls = error, []

    def generate(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        if self.error:
            raise self.error
        return Reply(self.answers[min(len(self.calls), len(self.answers)) - 1])


DOC = "note:fx:abc"
CHUNKS = [Chunk(DOC, 0, 21, "Six weeks of PT done."), Chunk(DOC, 40, 61, "Six weeks of PT done.")]
PASSAGES = [Passage("P1", CHUNKS[0]), Passage("P2", CHUNKS[1])]
LEAVES = [fx.CONSERVATIVE, fx.RADICULAR]


def answer(*items):
    return json.dumps({"evidence": [dict(zip(("criterion_id", "passage", "quote", "stance"), i,
                                             strict=True)) for i in items]})  # fmt: skip


def test_a_quote_is_placed_inside_the_passage_it_came_from():
    # The sentence occurs twice (copy-forward); the model cited the second passage.
    p = parse(answer((fx.CONSERVATIVE, "P2", "Six weeks of PT done.", "SUPPORTS")), LEAVES,
              PASSAGES)  # fmt: skip
    [c] = p.candidates
    assert (c.start_char, c.end_char, c.document_id, p.problems) == (40, 61, DOC, [])
    assert (p.dropped, p.unattributed) == (set(), 0)


def test_a_quote_not_in_its_passage_keeps_no_offsets_for_stage_1_to_decide():
    p = parse(answer((fx.CONSERVATIVE, "P1", "Six weeks of physical therapy", "SUPPORTS")),
              LEAVES, PASSAGES)  # fmt: skip
    [c] = p.candidates
    assert c.start_char is None and c.end_char is None


@pytest.mark.parametrize(
    ("item", "problem", "dropped", "unattributed"),
    [
        (("C9.made_up", "P1", "Six weeks of PT done.", "SUPPORTS"), "unknown criterion",
         set(), 1),
        ((["C3"], "P1", "Six weeks of PT done.", "SUPPORTS"), "unknown criterion", set(), 1),
        ((fx.CONSERVATIVE, "P7", "Six weeks of PT done.", "SUPPORTS"), "unknown passage",
         {fx.CONSERVATIVE}, 0),
        ((fx.CONSERVATIVE, [7], "Six weeks of PT done.", "SUPPORTS"), "unknown passage",
         {fx.CONSERVATIVE}, 0),
        ((fx.CONSERVATIVE, {"P": 1}, "Six weeks of PT done.", "SUPPORTS"), "unknown passage",
         {fx.CONSERVATIVE}, 0),
        ((fx.CONSERVATIVE, "P1", "   ", "SUPPORTS"), "empty quote", {fx.CONSERVATIVE}, 0),
        ((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", "MAYBE"), "stance",
         {fx.CONSERVATIVE}, 0),
        ((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", 7), "stance", {fx.CONSERVATIVE}, 0),
    ],
)  # fmt: skip
def test_bad_items_are_dropped_with_a_reason_and_remembered(item, problem, dropped, unattributed):
    # Review: a list-valued ID used to crash the whole run with a TypeError.
    p = parse(answer(item), LEAVES, PASSAGES)
    assert p.candidates == [] and problem in p.problems[0]
    assert (p.dropped, p.unattributed) == (dropped, unattributed)


@pytest.mark.parametrize(
    "item",
    [(fx.CONSERVATIVE, None, None, None), (fx.CONSERVATIVE, "", "", ""),
     (fx.CONSERVATIVE, "P1", " ", ""), (fx.CONSERVATIVE, "none", "", "none"),
     ("C9.made_up", None, "", None)],
)  # fmt: skip
def test_an_item_with_no_quote_and_no_stance_says_nothing(item):
    # Nov 1: 59 of 865 items on 40 validation cases, the model's "nothing for this criterion".
    p = parse(answer(item), LEAVES, PASSAGES)
    assert (p.candidates, p.problems, p.dropped, p.unattributed) == ([], [], set(), 0)
    assert p.nothing == [f"item 0: {item[0]!r}, no quote and no stance"]


@pytest.mark.parametrize(
    "item",
    [{"criterion_id": fx.CONSERVATIVE, "passage": "P1", "quote": "", "stance": "REFUTES"},
     {"criterion_id": fx.CONSERVATIVE, "passage": None, "quote": None, "stance": None,
      "note": "Six weeks of PT done."},
     {"criterion_id": fx.CONSERVATIVE, "evidence": "Six weeks of PT done."}],
)  # fmt: skip
def test_an_item_with_a_stance_or_anything_else_in_it_is_still_dropped(item):
    # A claimed refutation without its quote, or a quote under another key, could be the one
    # that mattered: it isn't silence (D-002).
    p = parse(json.dumps({"evidence": [item]}), LEAVES, PASSAGES)
    assert (p.candidates, p.nothing, p.dropped) == ([], [], {fx.CONSERVATIVE})


NOTE = "Six weeks of PT done. No fever."
SPLIT = [
    Passage("P1", Chunk(DOC, 0, 21, NOTE[:21])),
    Passage("P2", Chunk(DOC, 22, 31, "No fever.")),
]


@pytest.mark.parametrize("given", ["P1, P2", "p2 and P1", ["P2", "P1"], "", [], None, "P2, P9"])
def test_a_listed_or_blank_passage_is_read_where_the_quote_sits(given):
    # C8.2, Nov 1: Nemotron wrote "P1, P4" or "" for 26 items on 5 train cases.
    p = parse(answer((fx.RADICULAR, given, "No fever.", "REFUTES")), LEAVES, SPLIT)
    [c] = p.candidates
    assert (c.document_id, c.start_char, c.end_char) == (DOC, 22, 31)
    assert (p.problems, p.dropped, p.unattributed) == ([], set(), 0)
    assert p.resolved == [f"item 0: passage {given!r} read as P2, the one place holding the quote"]


def test_overlapping_passages_holding_the_same_place_count_once():
    overlap = [Passage("P1", Chunk(DOC, 0, 31, NOTE)), SPLIT[1]]
    [c] = parse(answer((fx.RADICULAR, "P1, P2", "No fever.", "REFUTES")), LEAVES,
                overlap).candidates  # fmt: skip
    assert (c.start_char, c.end_char) == (22, 31)


@pytest.mark.parametrize(
    ("given", "passages", "places"),
    [("P1, P2", PASSAGES, 2), ("", PASSAGES, 2), (None, PASSAGES, 2), ("P1, P2", SPLIT, 0),
     ("P8, P9", SPLIT, None), ("1", SPLIT, None)],
)  # fmt: skip
def test_a_listed_passage_is_still_dropped_unless_the_quote_sits_at_one_place(given, passages,
                                                                               places):  # fmt: skip
    # Two places (copy-forward) can't be told apart; no place, or no known ID, isn't a guess.
    quote = "Six weeks of PT done." if passages is PASSAGES else "Twelve weeks of PT."
    p = parse(answer((fx.CONSERVATIVE, given, quote, "SUPPORTS")), LEAVES, passages)
    assert p.candidates == [] and p.resolved == [] and p.dropped == {fx.CONSERVATIVE}
    assert p.problems[0].startswith(f"item 0: unknown passage {given!r}")
    assert (f"at {places} places" in p.problems[0]) == (places is not None)


def test_the_prompt_asks_for_one_passage_per_item():
    assert '"passage": "<one passage ID, such as P3>"' in spans.SYSTEM
    assert "P1, P2" not in spans.SYSTEM and spans.PROMPT_VERSION == "extract-v3"


def test_the_prompt_gives_the_request_date_so_dates_can_be_read_against_it():
    # D-043: "Onset: 2026-09-20." only refutes four weeks of care given the request date.
    case, hits = case_and_hits()
    calls = []

    class Client:
        def generate(self, messages, **kwargs):
            calls.append(messages)
            raise LLMError("stop here")

    extract(case, fx.TREE, hits, role="extraction_fast", client=Client())
    user = calls[0][-1]["content"]
    assert user.startswith(f"Request date: {case.requested_on.isoformat()}\n\nCriteria:")
    assert "as of the request date" in spans.SYSTEM


def test_fences_and_thinking_around_the_json_are_tolerated():
    body = answer((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", "supports"))
    text = f"<think>The PT note says six weeks.</think>\n```json\n{body}\n```"
    [c] = parse(text, LEAVES, PASSAGES).candidates
    assert c.stance == "SUPPORTS"


def test_prose_around_the_json_is_tolerated():
    body = answer((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", "SUPPORTS"))
    [c] = parse(f"Here is the evidence:\n{body}\nDone.", LEAVES, PASSAGES).candidates
    assert c.quote == "Six weeks of PT done."


@pytest.mark.parametrize(
    "text",
    [
        # Oct 29, a real sample: two objects in one answer.
        answer((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", "SUPPORTS"))
        + '\n{"note": "double-checked"}',
        # Re-check: an echoed empty template before the real answer must not read as silence.
        '{"evidence": []}\n' + answer((fx.CONSERVATIVE, "P1", "Six weeks of PT done.", "REFUTES")),
    ],
)
def test_an_answer_with_two_json_objects_is_unreadable_not_silence(text):
    with pytest.raises(ValueError, match="more than one"):
        parse(text, LEAVES, PASSAGES)


@pytest.mark.parametrize("text", ["I could not find anything.", '{"items": []}', "[1, 2]"])
def test_an_answer_that_isnt_the_json_asked_for_is_an_error(text):
    with pytest.raises(ValueError):
        parse(text, LEAVES, PASSAGES)


def test_each_chunk_is_shown_once_in_first_retrieved_order():
    hits = {"A": [Hit(CHUNKS[1], 2.0), Hit(CHUNKS[0], 1.0)], "B": [Hit(CHUNKS[0], 3.0)]}
    assert [(p.pid, p.chunk) for p in number_passages(hits)] == [
        ("P1", CHUNKS[1]),
        ("P2", CHUNKS[0]),
    ]


def test_the_prompt_never_asks_how_confident_the_model_is():
    # D-005: confidence is structural, never self-reported.
    hits = {leaf.id: [Hit(CHUNKS[0], 1.0)] for leaf in fx.TREE.leaves()}
    text = " ".join(m["content"] for m in build_messages(fx.TREE, hits, number_passages(hits)))
    assert not re.search(r"confiden|certain|probab|how sure|likel", text, re.IGNORECASE)
    assert all(leaf.claim in text for leaf in fx.TREE.leaves())


def case_and_hits():
    case = fx.cases()[0]
    from policylens.baselines.b1_naive import retrieve

    return case, retrieve(case, fx.TREE)


@pytest.mark.parametrize(
    ("error", "calls"),
    [(TruncatedError("cut off", partial="{"), 2), (LLMError("rate-limited upstream"), 1)],
)
def test_a_failed_call_is_reported_not_turned_into_silence(error, calls):
    # A truncated answer is sent again once; other errors were already retried by the client.
    case, hits = case_and_hits()
    model = FakeModel(error=error)
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=model)
    assert result.failed and result.candidates == [] and len(model.calls) == calls
    assert (result.retried is not None) == (calls == 2)


# Nov 1: 21 of 30 unreadable answers stopped right after a complete item, like this one.
UNCLOSED = answer((fx.CONSERVATIVE, "P1", "x", "SUPPORTS"))[: -len("]}")]


def test_an_answer_missing_its_closing_brackets_is_never_patched():
    with pytest.raises(ValueError):
        parse(UNCLOSED, LEAVES, PASSAGES)


@pytest.mark.parametrize(("sample", "temperature", "seed"), [(0, None, None), (2, 0.7, 2)])
def test_an_unreadable_answer_is_sent_again_once_as_a_new_draw(sample, temperature, seed):
    case, hits = case_and_hits()
    first = number_passages(hits)[0]
    good = answer((fx.CONSERVATIVE, "P1", first.chunk.text, "SUPPORTS"))
    model = FakeModel([UNCLOSED, good])
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=model,
                     sample_index=sample, temperature=temperature, seed=seed)  # fmt: skip
    assert result.failed is None and len(result.candidates) == 1
    assert result.retried.startswith("unparseable answer")
    (m1, k1), (m2, k2) = model.calls
    # The same request, sample and temperature, with a seed of its own: its own cache entry.
    assert m1 == m2 and k2 == {**k1, "seed": spans.RETRY_SEED + sample}
    assert k1["seed"] == seed and k2["seed"] != seed


def test_a_retry_that_fails_too_is_still_a_failure():
    case, hits = case_and_hits()
    model = FakeModel(["Sorry!", UNCLOSED])
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=model)
    assert result.failed.startswith("unparseable") and result.candidates == []
    assert result.retried.startswith("unparseable") and len(model.calls) == 2


def test_a_readable_answer_is_not_sent_again():
    case, hits = case_and_hits()
    model = FakeModel(answer())
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=model)
    assert (result.failed, result.retried, len(model.calls)) == (None, None, 1)


def test_a_read_passage_reaches_the_extraction_for_the_trace():
    case, hits = case_and_hits()
    first = number_passages(hits)[0]
    model = FakeModel(answer((fx.CONSERVATIVE, "P1, P99", first.chunk.text, "SUPPORTS")))
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=model)
    assert len(result.candidates) == 1 and result.problems == []
    assert result.resolved == ["item 0: passage 'P1, P99' read as P1, the one place holding the "
                               "quote"]  # fmt: skip


def test_an_unreadable_answer_is_a_failure_too():
    case, hits = case_and_hits()
    result = extract(case, fx.TREE, hits, role="extraction_fast", client=FakeModel("Sorry!"))
    assert result.failed.startswith("unparseable")


@pytest.mark.parametrize("error", [CacheMiss("offline"), DailyLimitError("free-models-per-day")])
def test_errors_that_would_fail_every_case_stop_the_run(error):
    case, hits = case_and_hits()
    with pytest.raises(type(error)):
        extract(case, fx.TREE, hits, role="extraction_fast", client=FakeModel(error=error))


def test_the_call_is_cached_by_tree_and_documents_with_a_bounded_answer():
    case, hits = case_and_hits()
    model = FakeModel(answer())
    extract(case, fx.TREE, hits, role="extraction_fast", client=model, tree_sha256="t" * 64)
    [(_, kwargs)] = model.calls
    assert kwargs["prompt_version"] == spans.PROMPT_VERSION
    assert kwargs["criteria_hash"] == "t" * 64
    assert kwargs["document_hashes"] == [d.sha256 for d in case.documents]
    assert kwargs["max_tokens"] == spans.MAX_TOKENS
    # Thinking is bounded, so the answer always has room (2 of 7 fixture cases ran out).
    assert kwargs["reasoning"]["max_tokens"] < spans.MAX_TOKENS // 2


@pytest.mark.parametrize("given", ["C3", " C3 ", " C3.conservative "])
def test_a_short_or_padded_criterion_id_naming_one_leaf_is_read_as_that_leaf(given):
    # The free model writes "C2" for tree v0's "C2.conservative_mgmt".
    p = parse(answer((given, "P1", "Six weeks of PT done.", "SUPPORTS")), LEAVES, PASSAGES)
    [c] = p.candidates
    assert (c.criterion_id, p.unattributed) == (fx.CONSERVATIVE, 0)


def test_a_short_criterion_id_naming_two_leaves_is_still_unknown():
    two = ["C3.conservative", "C3.other"]
    p = parse(answer(("C3", "P1", "Six weeks of PT done.", "SUPPORTS")), two, PASSAGES)
    assert (p.candidates, p.unattributed) == ([], 1)
    assert "unknown criterion" in p.problems[0]
