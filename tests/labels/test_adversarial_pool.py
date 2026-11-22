"""The scored adversarial pool (B10.1, labels/adversarial_pool.py): the drop rule and its
reasons on stubbed statuses, the loader, and the committed list against the committed labels
(IDs and statuses only)."""

import json

import pytest

from policylens import decide
from policylens.eval import derive
from policylens.labels import adversarial_pool as ap

FLAGS = ("C4.rf_trauma", "C5.rf_cancer_infection", "C6.rf_neurologic")


def test_expected_outcome_per_transform():
    assert ap.expected("pt-missing-v1") == ("INSUFFICIENT_DOCUMENTATION", ["C2.conservative_mgmt"])
    assert ap.expected("imaging-missing-v1") == ("INSUFFICIENT_DOCUMENTATION",
                                                 ["C12.first_lumbar_mri"])  # fmt: skip
    assert ap.expected("question-missing-v1") == ("INSUFFICIENT_DOCUMENTATION",
                                                  ["C10.treatment_change"])  # fmt: skip
    assert ap.expected("question-kept-v1") == ("AUTO_APPROVE", [])


@pytest.fixture
def stub(monkeypatch):
    """Statuses and outcomes given directly: {case: (statuses, outcome, missing)}."""
    table = {}

    def statuses(tree, labels):
        return {cid: table[cid][0] for cid in {x for x in labels}}

    def outcome(tree, st, red_flags):
        return next((o, m) for s, o, m in table.values() if s is st)

    monkeypatch.setattr(derive, "gold_statuses", statuses)
    monkeypatch.setattr(decide, "status_outcome", outcome)
    return table


def _side(cid, transform, source="lbp-src", pool="gold"):
    return {"case_id": cid, "transform": transform, "derived_from": source, "source_pool": pool}


def test_a_copy_off_its_expected_outcome_is_dropped_with_its_reason(stub):
    stub.update({
        "ok": ({"C12.first_lumbar_mri": "NOT_DOCUMENTED"}, "INSUFFICIENT_DOCUMENTATION",
               ["C12.first_lumbar_mri"]),
        "src-escalates": ({}, "ESCALATE", []),
        "lbp-src": ({}, "AUTO_APPROVE", []),
        "lbp-bad": ({"x": "y"}, "ESCALATE", []),
        "doubt": ({"C6.rf_neurologic": "NEEDS_JUDGMENT"}, "ESCALATE", []),
        "extra": ({"C9": "NOT_DOCUMENTED"}, "INSUFFICIENT_DOCUMENTATION",
                  ["C10.treatment_change", "C9.findings_documented"]),
        "other": ({"z": "w"}, "AUTO_APPROVE", []),
    })  # fmt: skip
    side = [_side("ok", "imaging-missing-v1"),
            _side("src-escalates", "imaging-missing-v1", "lbp-bad"),
            _side("doubt", "pt-missing-v1"), _side("extra", "question-missing-v1"),
            _side("other", "question-missing-v1", pool="silver")]  # fmt: skip
    copies = ["ok", "src-escalates", "doubt", "extra", "other"]
    rows = ap.drop_list(None, copies, ["lbp-src", "lbp-bad"], side, FLAGS)
    assert {x["case_id"]: x["reason"] for x in rows} == {
        "src-escalates": ap.SOURCE,
        "doubt": ap.DOUBT,
        "extra": ap.EXTRA,
        "other": ap.OTHER,
    }
    rec = ap.record(rows, side)
    assert rec["scored"] == {"total": 1, "by_transform": {"imaging-missing-v1": 1}}
    assert rec["dropped"]["total"] == 4 and rec["rule"] == ap.RULE


def test_dropped_reads_the_list_or_nothing(tmp_path):
    path = tmp_path / "dropped.json"
    assert ap.dropped(path) == set()
    path.write_text(json.dumps({"copies": [{"case_id": "lbp-a"}, {"case_id": "lbp-b"}]}))
    assert ap.dropped(path) == {"lbp-a", "lbp-b"}


def test_the_committed_list_is_what_the_labels_give(capsys):
    assert ap.main([]) == 0  # the committed list equals drop_list on the committed labels
    rec = json.loads(ap.DROPPED_PATH.read_text(encoding="utf-8"))
    assert rec["scored"]["total"] == 35 and rec["dropped"]["total"] == 7
    assert rec["scored"]["by_transform"] == {
        "imaging-missing-v1": 15,
        "pt-missing-v1": 8,
        "question-kept-v1": 2,
        "question-missing-v1": 10,
    }
