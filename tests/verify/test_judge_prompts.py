"""Card F2's 12 judge prompt versions: judge-v0 unchanged, the examples from silver-train only,
and nothing in any version that the judge may not see."""

import importlib.util
import json
from pathlib import Path

import pytest

from policylens.config import CASES_DEV_DIR
from policylens.data import cases as case_io
from policylens.verify import judge
from tests.fixtures import pipeline as fx

ROOT = Path(__file__).resolve().parents[2]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_twelve_distinct_versions_and_the_base_with_none_is_judge_v0():
    versions = judge.prompt_versions()
    assert len(versions) == 12 and len({v.version for v in versions}) == 12
    assert len({v.system for v in versions}) == 12
    assert judge.prompt() == judge.DEFAULT == judge.Prompt("judge-v0", judge.SYSTEM)
    assert judge.build_messages([], judge.DEFAULT) == judge.build_messages([])


@pytest.mark.parametrize("version", judge.prompt_versions(), ids=lambda v: v.version)
def test_every_version_asks_for_the_same_answer_and_carries_no_stance(version):
    assert version.system.endswith(judge.ANSWER)
    for word in ("SUPPORTS", "REFUTES", "stance", "rubric", "guideline", "LCD"):
        assert word not in version.system, word


def test_the_examples_are_silver_train_and_balanced():
    data = json.loads(judge.EXAMPLES_PATH.read_text(encoding="utf-8"))
    assert data["partition"] == "train" and len(data["examples"]) == 6
    train = {c.case_id for c in case_io.read_cases(CASES_DEV_DIR / "train.jsonl")}
    assert {x["case_id"] for x in data["examples"]} <= train  # never a labeled partition
    labels = [x["label"] for x in judge.examples()]
    assert sorted(labels[:3]) == ["CONTRADICTS", "ENTAILS", "NEITHER"]
    assert sorted(labels) == sorted(["CONTRADICTS", "ENTAILS", "NEITHER"] * 2)
    k3, k6 = judge.prompt("careful", 3).system, judge.prompt("careful", 6).system
    assert k3.count("Label: ") == 3 and k6.count("Label: ") == 6


class Reply:
    def __init__(self, text):
        self.text, self.model_served, self.provider = text, "fake", "fake"
        self.cached, self.usage = False, {}


class Recorder:
    """A judge client that labels every item ENTAILS and keeps what it was sent."""

    def __init__(self):
        self.calls = []

    def generate(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        n = messages[-1]["content"].count("Item ")
        return Reply(json.dumps({"verdicts": [{"item": i, "label": "ENTAILS"}
                                              for i in range(1, n + 1)]}))  # fmt: skip


def test_a_version_is_sent_under_its_own_name_and_system():
    case, client = fx.cases()[0], Recorder()
    items = [judge.Item(1, "Eight weeks of home exercise.", "The claim.")]
    version = judge.prompt("strict", 3)
    sample = judge.judge_sample(case, items, client=client, version=version)
    ((messages, kwargs),) = client.calls
    assert kwargs["prompt_version"] == version.version
    assert messages[0]["content"] == version.system and sample.labels == {1: "entailment"}
    assert judge.verifier_id(3, version.version).endswith(f"@{version.version}:n=3")


def test_the_foundation_trials_score_every_version_and_choose_by_the_simpler_tie():
    ft = _script("f2_foundation_trials")
    runs, meta = ft.trials(fx.TREE, fx.cases(), labels=fx.gold(), client=Recorder())
    assert len(runs) == 12 and meta["cases"] > 0
    # every version answers alike here, so every macro-F1 ties: the base with none wins
    from policylens.train import finetune

    chosen = finetune.select(runs, simpler=lambda c: (c["shots"], c["wording_rank"]))
    assert chosen["point"] == "judge-v0"


def test_the_baseline_trials_tie_keeps_support_v1_and_otherwise_the_best_wins():
    bt = _script("f2_baseline_trials")

    def trial(t, w, m, f1):
        return {"template": t, "width": w, "mapping": m, "macro_f1": f1}

    tied = [trial("negation", 1, "margin", 0.70004), trial("claim", 0, "argmax", 0.70001)]
    assert bt.choose(tied)["template"] == "claim"  # equal to 4 places: support-v1 stays
    better = [trial("claim", 0, "argmax", 0.70), trial("framed", 1, "argmax", 0.72)]
    assert bt.choose(better)["template"] == "framed"
    others = [trial("framed", 1, "margin", 0.8), trial("negation", 0, "argmax", 0.8)]
    assert bt.choose(others)["template"] == "negation"  # the earlier setting
    assert len(bt.settings()) == 12


def test_the_baseline_items_are_c10_3s_validation_pairs():
    bt = _script("f2_baseline_trials")
    from policylens.train.verifier_data import silver_pairs

    found = bt.items(fx.cases(), fx.gold(), fx.TREE)  # raises if they differ
    assert len(found) == len(silver_pairs(fx.cases(), fx.gold(), fx.TREE)[0]) > 0
