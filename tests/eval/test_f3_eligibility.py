"""D-064's table: card F3's eligibility rule (field 10 (a)) on the committed dev-test runs.

It reads dev files and committed runs only (scripts/f3_eligibility.py).
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "evals/results"
RUNS = {  # the ladder's order (card F3, field 10 (b))
    "B0": ("2026-12-03-b0-dev-test", "2026-12-03-b0-adversarial"),
    "classical": ("2026-12-03-classical-f3-dev-test", "2026-12-03-classical-f3-adversarial"),
    "B1": ("2026-12-03-b1-dev-test", "2026-12-03-b1-adversarial"),
    "PolicyLens": ("2026-11-23-pipeline-dev-test", "2026-12-03-pipeline-adversarial"),
}


def _script():
    spec = importlib.util.spec_from_file_location(
        "f3_eligibility", ROOT / "scripts/f3_eligibility.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_d_064s_table_comes_from_the_committed_runs():
    f3 = _script()
    dev = f3.Dev()
    assert len(dev.slice) == 30 and len(dev.criterion_5) == 8
    rows = {name: f3.row(dev, RESULTS / a, RESULTS / b) for name, (a, b) in RUNS.items()}
    b0, classical, ours = rows["B0"], rows["classical"], rows["PolicyLens"]
    assert (b0["gold"]["false_approvals"], b0["silver"]["escalation_precision"]) == (1, [8, 15])
    assert b0["criterion_5"] == [6, 8]
    assert classical["silver"]["false_approvals"] == 2 and classical["criterion_5"] == [0, 8]
    assert ours["gold"]["escalation_precision"] == [19, 39]
    assert ours["silver"]["escalation_precision"] == [13, 36]
    assert ours["gold"]["approvals"] == ours["silver"]["approvals"] == 0
    assert ours["criterion_5"] == [2, 8]  # it escalates 5 of the 8 (D-064)
    b1 = rows["B1"]
    assert (b1["gold"]["false_approvals"], b1["silver"]["false_approvals"]) == (2, 8)
    assert b1["gold"]["red_flag_to_records_request"] == 4
    assert b1["silver"]["escalation_precision"] == [5, 16] and b1["criterion_5"] == [6, 8]
    # No candidate is eligible, so field 11's fallback applies (D-064).
    assert not any(r["eligible"] for r in rows.values())
