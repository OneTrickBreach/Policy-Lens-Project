"""Another row's model loads by import path inside policylens, and nowhere else."""

import sys
import types

import pytest

from policylens import plugins


@pytest.fixture
def row(monkeypatch):
    module = types.ModuleType("policylens._fake_row")
    module.calls = []
    module.make = lambda *args: module.calls.append(args) or "model"
    module.not_callable = 3
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


def test_the_factory_is_called_with_the_file_when_one_is_given(row, tmp_path):
    weights = tmp_path / "w.json"
    weights.write_text("{}", encoding="utf-8")
    assert plugins.load("policylens._fake_row:make") == "model"
    assert plugins.load("policylens._fake_row:make", weights) == "model"
    assert row.calls == [(), (weights.resolve(),)]


@pytest.mark.parametrize("spec", ["os:getcwd", "tests.fake:make", "policylens._fake_row",
                                  "policylens._fake_row:make()", "policylens..x:make"])  # fmt: skip
def test_only_a_factory_inside_policylens_loads(row, spec):
    with pytest.raises(ValueError, match="inside policylens"):
        plugins.load(spec)


def test_a_missing_or_uncallable_factory_is_refused(row):
    for spec in ("policylens._fake_row:absent", "policylens._fake_row:not_callable"):
        with pytest.raises(ValueError, match="no callable"):
            plugins.load(spec)


def test_a_holdout_file_is_refused_before_the_factory_runs(row, tmp_path):
    for path in (tmp_path / "holdout" / "w.json", tmp_path / "silver_holdout.jsonl"):
        with pytest.raises(PermissionError):
            plugins.load("policylens._fake_row:make", path)
    assert row.calls == []
