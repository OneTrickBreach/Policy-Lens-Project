"""No system reads a case's pool or generator record: they would tell it what was planted.

Track B's request (PR #2): `PARequest.pool` (gold or silver) and `generator` describe how a
case was made. A system that read them could tell a silver case from a gold one, or a
prompt version from its planted difficulties. Each system must decide the same way whatever
those fields say. B10.1's copies carry `pool = "adversarial"` (docs/specs/pt-missing-copies.md
flags it to Track C), so the same holds for that pool: the runner hands each system the whole
case, and these tests are what keep the field out of every decision and every model input.
"""

import ast
from pathlib import Path

import pytest

from policylens.baselines import b0_keywords, b1_naive, classical
from policylens.baselines.b0_keywords import Rule, RuleSet
from policylens.config import REPO_ROOT
from tests.baselines.test_b1 import GoldModel
from tests.baselines.test_classical import GoldClassical
from tests.fixtures import pipeline as fx
from tests.test_pipeline import GoldNLI, pipeline

DISGUISES = [
    {"pool": "silver", "generator": {"model": "other", "prompt_version": "x", "seed": "9"}},
    {"pool": "adversarial", "generator": {}},
]


def same(a, b):
    def view(d):
        return d.outcome, [(r.criterion_id, r.status, [e.span for e in r.evidence])
                           for r in d.criterion_results]  # fmt: skip

    return view(a) == view(b)


@pytest.mark.parametrize("disguise", DISGUISES)
def test_no_system_decides_differently_for_another_pool_or_generator(disguise, tmp_path):
    rules = RuleSet("v0", {k: Rule(tuple(v["supports"]), tuple(v.get("refutes", ())),
                                   v.get("min_weeks"))
                           for k, v in fx.B0_RULES["rules"].items()})  # fmt: skip
    for case in fx.cases():
        other = case.model_copy(update=disguise)
        labels = [g for g in fx.gold() if g.case_id == case.case_id]
        kw = dict(red_flags=fx.RED_FLAGS, commit="abc1234")
        assert same(
            b0_keywords.decide_case(case, fx.TREE, rules, **kw),
            b0_keywords.decide_case(other, fx.TREE, rules, **kw),
        )
        assert same(
            b1_naive.decide_case(case, fx.TREE, client=GoldModel(labels), **kw).decision,
            b1_naive.decide_case(other, fx.TREE, client=GoldModel(labels), **kw).decision,
        )
        p = pipeline(GoldModel(labels), tmp_path, GoldNLI())
        assert same(p.decide_case(case, fx.TREE, **kw).decision,
                    p.decide_case(other, fx.TREE, **kw).decision)  # fmt: skip
        # Card F3's classical row: its hook hands the model the chart only (baselines/classical.py)
        model = GoldClassical()
        assert same(classical.decide_case(case, fx.TREE, model, threshold=0.0, **kw),
                    classical.decide_case(other, fx.TREE, model, threshold=0.0, **kw))  # fmt: skip
        assert model.charts[0] == model.charts[1]


class Recording:
    """Passes every call to `inner` and keeps what the system sent it."""

    def __init__(self, inner):
        self.inner, self.sent = inner, []

    def generate(self, messages, **kwargs):
        self.sent.append(repr((messages, sorted(kwargs.items()))))
        return self.inner.generate(messages, **kwargs)


class RecordingNLI(GoldNLI):
    """GoldNLI that keeps every (premise, hypothesis) pair it was asked to judge."""

    def __init__(self):
        super().__init__()
        self.seen = []

    def probs(self, pairs):
        self.seen += [tuple(p) for p in pairs]
        return super().probs(pairs)


@pytest.mark.parametrize("disguise", DISGUISES)
def test_no_model_is_sent_anything_that_depends_on_pool_or_generator(disguise, tmp_path):
    # The test above can't see a leak into a prompt: its fake model answers from gold whatever
    # the prompt says. So the inputs themselves are compared: B1's and the pipeline's prompts
    # and the verifier's pairs are the same, call for call, whatever the two fields say.
    kw = dict(red_flags=fx.RED_FLAGS, commit="abc1234")
    calls = 0
    for case in fx.cases():
        labels = [g for g in fx.gold() if g.case_id == case.case_id]
        seen = []
        for c in (case, case.model_copy(update=disguise)):
            b1 = Recording(GoldModel(labels))
            b1_naive.decide_case(c, fx.TREE, client=b1, **kw)
            llm, nli = Recording(GoldModel(labels)), RecordingNLI()
            pipeline(llm, tmp_path, nli).decide_case(c, fx.TREE, **kw)
            seen.append((sorted(b1.sent), sorted(llm.sent), sorted(nli.seen)))
        assert seen[0] == seen[1], case.case_id
        calls += len(seen[0][0]) + len(seen[0][1]) + len(seen[0][2])
    assert calls  # the models were called, so the comparison compared something


# The code that decides: everything a system runs between the case and its Decision. The LLM
# client is left out, since it is handed messages, never a case.
SYSTEM_CODE = ["baselines", "extract", "retrieval", "verify", "decide", "pipeline.py",
               "local_models.py"]  # fmt: skip


def test_no_system_module_reads_pool_or_generator():
    # A static backstop for the two tests above, which only run the fixture cases: no system
    # module touches an attribute or key named `pool` or `generator`. `self.pool` (the
    # retriever's rerank pool size) is the retriever's own setting, not the case's.
    fields = ("pool", "generator")
    found = []
    for entry in SYSTEM_CODE:
        path = REPO_ROOT / "policylens" / entry
        for file in sorted(path.rglob("*.py")) if path.is_dir() else [path]:
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                own = isinstance(getattr(node, "value", None), ast.Name) and node.value.id == "self"
                attribute = isinstance(node, ast.Attribute) and node.attr in fields and not own
                key = isinstance(node, ast.Constant) and node.value in fields
                if attribute or key:
                    found.append(f"{Path(file).relative_to(REPO_ROOT).as_posix()}:{node.lineno}")
    assert not found, f"a system reads a case's pool or generator: {found}"
