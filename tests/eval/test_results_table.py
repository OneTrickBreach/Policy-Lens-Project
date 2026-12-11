"""The final report's results tables (scripts/results_table.py): replayed from the logged runs.

It reads dev files and committed runs only, and runs no model.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _script():
    spec = importlib.util.spec_from_file_location(
        "results_table", ROOT / "scripts/results_table.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_card_f2s_table_replays_the_logged_run_exactly():
    rt = _script()
    f2, problems = rt.f2_replay()
    assert problems == []
    assert (f2["pairs"], f2["gold_spans"], f2["slice_n"]) == (871, 549, 35)
    deep = f2["summary"]["deep"]
    assert deep["median_seed"] == "s20261032" and deep["support_precision"]["seeds"] == 3
    assert round(deep["support_precision"]["mean"], 3) == 0.851
    assert round(deep["catch_rate"]["mean"], 3) == 0.610
    assert f2["runs"]["baseline"]["only"]["support_precision"]["successes"] == 178
    assert not any(s["eligible"] for s in f2["summary"].values())
    assert f2["rule"] == {**f2["rule"], "chosen": None, "advisory": True, "veto": "baseline"}


def test_card_f3s_table_matches_each_runs_own_metrics():
    rt = _script()
    rows, problems = rt.f3_rows()
    assert problems == []
    assert list(rows) == ["B0", "classical", "B1", "PolicyLens"]
    assert rows["PolicyLens"]["gold"]["escalation_precision"] == [19, 39]
    assert not any(r["eligible"] for r in rows.values())


def test_the_d_042_split_adds_back_to_each_rows_logged_numbers():
    rt = _script()
    f2, problems = rt.f2_replay()
    assert problems == []
    split = rt.exposure_split(f2)
    for row, g in split["F2"].items():
        assert g["seed"] == f2["summary"][row]["median_seed"]
        med = f2["runs"][row][g["seed"]]
        assert g["exposed"]["cases"] == g["unexposed"]["cases"] == 20
        for k in ("precision", "catch"):
            whole = med["support_precision"] if k == "precision" else med["slice"]["catch_rate"]
            assert (
                g["exposed"][k]["successes"] + g["unexposed"][k]["successes"] == whole["successes"]
            )
            assert g["exposed"][k]["n"] + g["unexposed"][k]["n"] == whole["n"]
        assert g["owner-read"]["cases"] == {"baseline": 5, "classical": 5}.get(row, 10)
    ours = split["F3"]["PolicyLens"]
    assert ours["exposed"]["escalation_precision"] == [9, 19]
    assert ours["unexposed"]["escalation_precision"] == [10, 20]


def test_row_owners_come_from_the_freeze_record_not_from_names_in_code():
    rt = _script()
    owners = rt.owner_handles()
    assert set(owners) == {"F2", "F3"}
    # The two Track C rows on each card share a labeler, the others each have their own track's.
    assert owners["F2"]["deep"] == owners["F2"]["foundation"] == owners["F3"]["PolicyLens"]
    assert owners["F3"]["B1"] == owners["F3"]["PolicyLens"]
    assert len(set(owners["F2"].values())) == 3
    source = (ROOT / "scripts/results_table.py").read_text(encoding="utf-8")
    assert all(f'"{h}"' not in source for h in set(owners["F2"].values()))


def test_a_changed_number_is_reported_not_passed():
    rt = _script()
    assert rt._diff({"a": 1.0, "b": [1, 2]}, {"a": 1.0 + 1e-15, "b": [1, 2]}) == []
    assert rt._diff({"a": 0.5}, {"a": 0.51}) == [".a: 0.5, logged 0.51"]
    assert rt._diff({"a": 1}, {"a": 1, "b": 2}) == [".b: missing"]
    assert rt._diff({"x": [1]}, {"x": [1, 2]}) == [".x: 1 items, logged 2"]


def test_the_command_prints_both_tables_and_reproduced_into_a_cp1252_pipe():
    # The README's command, redirected as on Windows, where a pipe is cp1252 and has no "→".
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts/results_table.py")],
        capture_output=True,
        cwd=ROOT,
        env=env,
        check=False,
    )
    assert run.returncode == 0, run.stderr.decode("utf-8", "replace")[-2000:]
    out = run.stdout.decode("utf-8")
    assert "| Deep: DeBERTa-v3-base, fine-tuned (verifier v1) | 3 |" in out
    assert "| PolicyLens | 0; 0 | 0 of 0; 0 of 0 | 19/39; 13/36 |" in out
    assert out.rstrip().endswith("Reproduced")
