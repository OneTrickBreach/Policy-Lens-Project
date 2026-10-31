"""No system reads a case's pool or generator record: they would tell it what was planted.

Track B's request (PR #2): `PARequest.pool` (gold or silver) and `generator` describe how a
case was made. A system that read them could tell a silver case from a gold one, or a
prompt version from its planted difficulties. Each system must decide the same way whatever
those fields say.
"""

import pytest

from policylens.baselines import b0_keywords, b1_naive
from policylens.baselines.b0_keywords import Rule, RuleSet
from tests.baselines.test_b1 import GoldModel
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
