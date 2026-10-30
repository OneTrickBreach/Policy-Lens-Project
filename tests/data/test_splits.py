"""Partition and pool assignment (B6.4): seeded, patient-level, stratified by red-flag branch,
exact quotas, opaque case IDs (docs/specs/cases-splits.md)."""

from collections import Counter

import pytest

from policylens.data import splits


def _cohort(n=600, red=122):
    return [(f"p{i:04d}", "red_flag" if i < red else "uncomplicated") for i in range(n)]


def test_same_seed_same_assignment_and_different_seed_differs():
    a = splits.assign(_cohort())
    assert a == splits.assign(_cohort())
    assert a == splits.assign(list(reversed(_cohort())))  # input order doesn't matter
    assert a != splits.assign(_cohort(), seed=1)


def test_every_patient_once_and_quotas_exact():
    a = splits.assign(_cohort())
    assert len({x.patient_id for x in a}) == len(a) == 600
    counts = Counter((x.partition, x.pool) for x in a)
    for p, (gold, silver) in splits.QUOTAS.items():
        assert counts[p, "gold"] == gold and counts[p, "silver"] == silver
    assert sum(counts[p, "spare"] for p in splits.PARTITIONS) == 600 - 520


def test_stratified_by_red_flag_branch():
    a = splits.assign(_cohort())
    for p in splits.PARTITIONS:
        members = [x for x in a if x.partition == p]
        share = sum(x.branch == "red_flag" for x in members) / len(members)
        assert abs(share - 122 / 600) < 0.02, (p, share)
    dev_test_red = sum(1 for x in a if x.partition == "dev-test" and x.branch == "red_flag"
                       and x.pool != "spare")  # fmt: skip
    assert dev_test_red >= 12  # F3's supporting direction needs red-flag patients


def test_pools_come_in_order_and_case_ids_are_opaque():
    a = splits.assign(_cohort())
    for p in splits.PARTITIONS:
        pools = [x.pool for x in sorted((x for x in a if x.partition == p), key=lambda x: x.order)]
        assert pools == sorted(pools, key=["gold", "silver", "spare"].index)
    ids = [x.case_id for x in a]
    assert len(set(ids)) == len(ids)
    for x in a:
        assert x.case_id.startswith("lbp-") and len(x.case_id) == 14
        for word in ("gold", "silver", "train", "hold", "dev", "red", "flag"):
            assert word not in x.case_id[4:]
    assert {x.split for x in a if x.partition == "holdout"} == {"holdout"}
    assert {x.split for x in a if x.partition != "holdout"} == {"dev"}


def test_too_few_patients_or_duplicates_are_refused():
    with pytest.raises(ValueError, match="needed"):
        splits.assign(_cohort(n=500))
    with pytest.raises(ValueError, match="unique"):
        splits.assign(_cohort() + [("p0001", "red_flag")])


def test_round_trip_through_the_record(tmp_path):
    a = splits.assign(_cohort())
    path = splits.write(a, "0" * 64, tmp_path / "assignment.json")

    def key(x):
        return (x.patient_id, x.case_id, x.partition, x.pool, x.order)

    assert sorted(map(key, splits.load(path))) == sorted(map(key, a))
