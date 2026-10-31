"""The LLM draft: verbatim clauses or a reported problem, never a silent guess. No network."""

import copy
import json
from dataclasses import dataclass, field

import pytest

from policylens.criteria import extract, tree
from policylens.llm import CacheMiss, TruncatedError, models
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE


@dataclass
class Reply:
    text: str
    cached: bool = False
    model_served: str = "nvidia/stub"
    usage: dict = field(default_factory=dict)


class Stub:
    """Stands in for the LLM client: answers `text`, or raises `error`."""

    def __init__(self, text="", error=None):
        self.text, self.error, self.calls = text, error, []

    def generate(self, messages, **kw):
        self.calls.append({"messages": messages, **kw})
        if self.error:
            raise self.error
        return Reply(self.text)


def _answer(**changes) -> dict:
    """The fixture tree, as a model would write it."""
    flags = {
        "id": "C1.flags",
        "operator": "LEAF",
        "clause": "Major trauma\nFever\nChills",
        "type": "objective",
        "claim": "The patient has major trauma, fever or chills.",
    }
    care = {
        "id": "C2.care",
        "operator": "LEAF",
        "clause": "after four weeks of conservative care",
        "type": "judgment",
        "claim": "The patient had a reasonable trial of conservative care.",
    }
    root = {"id": "C0.root", "operator": "AND", "clause": "Coverage needs a documented reason.",
            "children": [flags, care]}  # fmt: skip
    care.update(changes)
    return {"root": root}


def _draft(text, **kw):
    return extract.draft(POLICY, MANIFEST, POLICY.text, client=Stub(text), **kw)


def test_a_good_answer_becomes_a_tree():
    d = _draft(json.dumps(_answer()))
    assert d.failed is None and d.problems == []
    assert [leaf.id for leaf in d.tree.leaves()] == ["C1.flags", "C2.care"]
    assert [leaf["id"] for leaf in d.leaves] == ["C1.flags", "C2.care"]


def test_thinking_and_code_fences_are_tolerated():
    d = _draft("<think>the list…</think>\n```json\n" + json.dumps(_answer()) + "\n```")
    assert d.tree is not None


def test_a_paraphrased_clause_is_a_problem_not_a_guess():
    d = _draft(json.dumps(_answer(clause="after a month of conservative care")))
    assert d.tree is None
    assert any("isn't verbatim" in p for p in d.problems)
    assert [leaf["id"] for leaf in d.leaves] == ["C1.flags"]  # the good leaf is still compared


@pytest.mark.parametrize(
    "clause",
    [
        "order",  # occurs twice: placing it at the first would be a guess
        "Documentation Requirements\nAn order",  # a heading joined to part of the next line
    ],
)
def test_clauses_follow_the_trees_placement_rules(clause):
    d = _draft(json.dumps(_answer(clause=clause)))
    assert d.tree is None and any("can't be placed" in p for p in d.problems), d.problems


def test_the_raw_answer_is_kept_and_run_metadata_is_not(tmp_path):
    raw = '{"root": {} '  # unreadable
    d = _draft(raw)
    assert d.failed and d.raw == raw
    extract._save(tmp_path / "s0.json", d)
    saved = json.loads((tmp_path / "s0.json").read_text(encoding="utf-8"))
    assert saved["raw"] == raw and "cached" not in saved


@pytest.mark.parametrize(
    "changes, problem",
    [
        ({"type": "probably"}, "isn't one of the four"),
        ({"claim": ""}, "no claim"),
        ({"operator": "MAYBE"}, "isn't AND, OR or LEAF"),
        ({"operator": "OR", "children": []}, "at least 2 children"),
    ],
)
def test_malformed_nodes_are_problems(changes, problem):
    d = _draft(json.dumps(_answer(**changes)))
    assert d.tree is None and any(problem in p for p in d.problems), d.problems


@pytest.mark.parametrize("text", ['{"root": {}} {"root": {}}', "no JSON here", "[1, 2]"])
def test_unreadable_answers_fail_loudly(text):
    d = _draft(text)
    assert d.failed and "unreadable" in d.failed and d.tree is None


def test_a_failed_call_is_reported_and_a_cache_miss_stops_the_run():
    d = extract.draft(POLICY, MANIFEST, POLICY.text,
                      client=Stub(error=TruncatedError("cut off", partial="{")))  # fmt: skip
    assert d.failed.startswith("TruncatedError")
    with pytest.raises(CacheMiss):
        extract.draft(POLICY, MANIFEST, POLICY.text, client=Stub(error=CacheMiss("offline")))


def test_the_call_uses_the_free_nemotron_and_never_shows_the_steward_list():
    stub = Stub(json.dumps(_answer()))
    for i in range(extract.SAMPLES):
        extract.draft(POLICY, MANIFEST, POLICY.text, sample_index=i, client=stub)
    model = models.ROLES[extract.ROLE]
    assert models.is_free(model) and models.family(model) == "nvidia"  # never Gemma (D-010)
    first, second = stub.calls[0], stub.calls[1]
    assert first["role"] == extract.ROLE and first["prompt_version"] == extract.PROMPT_VERSION
    assert (first["temperature"], first["seed"]) == (None, None)
    assert (second["temperature"], second["seed"], second["sample_index"]) == (0.7, 1, 1)
    # Card F1's Week 9 samples (--sample-offset 3) are new draws, never these drafts replayed.
    extract.draft(POLICY, MANIFEST, POLICY.text, sample_index=3, client=stub)
    assert (stub.calls[-1]["temperature"], stub.calls[-1]["seed"]) == (0.7, 3)
    prompt = json.dumps(first["messages"])
    for leaf in tree.load_tree().leaves():  # card F1: the reference is never shown
        assert leaf.claim not in prompt and leaf.id not in prompt
    assert "confiden" not in prompt.lower() and "how sure" not in prompt.lower()  # D-005


def test_compare_lists_matches_types_and_dangerous_typing():
    reference, _ = tree.build(SOURCE, POLICY, MANIFEST)
    good = _draft(json.dumps(_answer()))
    risky = _draft(json.dumps(_answer(type="temporal")))
    report = extract.compare(reference, [good, risky])
    assert "`C2.rf` | objective | `C1.flags` | objective |" in report
    assert "`C3.care` | temporal | `C2.care` | judgment (differs)" in report
    assert "`C4.order` | objective | none |" in report
    assert "dangerous typing" not in report  # temporal → judgment is the safe direction
    reference_risky = reference.model_copy(deep=True)
    reference_risky.root.children[0].children[1].type = reference_risky.root.children[0] \
        .children[1].type.__class__("judgment")  # fmt: skip
    assert "**dangerous typing**" in extract.compare(reference_risky, [risky])
    assert "outside the 8–10 leaves" in report  # 2 leaves is schema-valid, not a usable draft


def test_compare_flags_a_dangerous_typing_below_the_match():
    # An OBJECTIVE draft leaf that swallows a JUDGMENT clause, overlapping it under 50%.
    source = copy.deepcopy(SOURCE)
    care = source["root"]["children"][0]["children"][1]
    care.update(clause="four weeks of conservative care", type="judgment")
    reference, _ = tree.build(source, POLICY, MANIFEST)
    broad = "Without a red flag, MRI is covered after four weeks of conservative care."  # 42%
    d = _draft(json.dumps(_answer(clause=broad, type="objective")))
    report = extract.compare(reference, [d])
    assert "`C3.care` | judgment | none |" in report
    assert "**Possible dangerous typing:** draft `C2.care` (objective) overlaps `C3.care`" in report
