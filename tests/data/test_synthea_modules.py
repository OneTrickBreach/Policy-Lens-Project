"""The Synthea modules (B6.1): committed JSON matches the builder, the state graph is sound,
and, with Java and the pinned jar, a small cohort is deterministic and passes its checks."""

import json
import shutil

import pytest

from policylens.data.synthea import build_modules, cohort, run


def _targets(state: dict):
    if "direct_transition" in state:
        yield state["direct_transition"]
    for key in ("distributed_transition", "conditional_transition"):
        for row in state.get(key, []):
            yield row["transition"]


def _codes(o):
    if isinstance(o, dict):
        if {"system", "code", "display"} <= o.keys():
            yield o
        for v in o.values():
            yield from _codes(v)
    elif isinstance(o, list):
        for v in o:
            yield from _codes(v)


@pytest.mark.parametrize("name", list(build_modules.modules()))
def test_committed_json_matches_builder(name):
    committed = (build_modules.HERE / f"{name}.json").read_text(encoding="utf-8")
    assert committed == build_modules.render(build_modules.modules()[name]), (
        "rebuild with: uv run python -m policylens.data.synthea.build_modules"
    )


@pytest.mark.parametrize("name", list(build_modules.modules()))
def test_state_graph_is_closed_and_reachable(name):
    states = build_modules.modules()[name]["states"]
    reached = {t for s in states.values() for t in _targets(s)} | {"Initial"}
    dangling = {t for t in reached if t not in states}
    assert not dangling, dangling
    assert reached == set(states), set(states) - reached
    assert "Terminal" in states


@pytest.mark.parametrize("name", list(build_modules.modules()))
def test_distributions_sum_to_one(name):
    for sname, s in build_modules.modules()[name]["states"].items():
        if "distributed_transition" in s:
            total = sum(r["distribution"] for r in s["distributed_transition"])
            assert abs(total - 1) < 1e-9, (sname, total)


@pytest.mark.parametrize("name", list(build_modules.modules()))
def test_only_snomed_loinc_rxnorm_and_no_cpt(name):
    module = build_modules.modules()[name]
    systems = {c["system"] for c in _codes(module)}
    assert systems <= {"SNOMED-CT", "LOINC", "RxNorm"}, systems
    assert "cpt" not in json.dumps(module).lower()


def test_rates_in_the_module_match_the_spec_table():
    assert dict(build_modules.RED_FLAG_TYPES) == {
        "cancer": 0.30, "neuro_deficit": 0.25, "cauda_equina": 0.15, "infection": 0.10,
        "trauma_osteoporosis": 0.10, "weight_loss_night": 0.10}  # fmt: skip
    assert dict(build_modules.CARE_BUCKETS) == {"none": 0.10, "under_4": 0.25, "w4_6": 0.25,
                                                "w6_12": 0.40}  # fmt: skip
    assert dict(build_modules.TREATMENT) == {"surgery": 0.30, "injection": 0.40, "none": 0.30}


def test_pt_visit_counts_land_in_their_buckets():
    # n visits with gaps alternating 3 and 4 days span 3(n-1)+ceil... days: the bucket the
    # renderer measures must be the one the count was drawn for.
    for bucket, counts in build_modules.PT_VISITS.items():
        for n in counts:
            gaps = [3 if i % 2 == 0 else 4 for i in range(n - 1)]
            weeks = sum(gaps) // 7
            measured = "under_4" if weeks < 4 else "w4_6" if weeks <= 6 else "w6_12"
            assert measured == bucket, (bucket, n, weeks)


needs_synthea = pytest.mark.skipif(
    shutil.which("java") is None or not run.DEFAULT_JAR.exists(),
    reason="needs Java 17 and the pinned Synthea jar in .cache/synthea/",
)


@pytest.mark.slow
@needs_synthea
def test_small_cohort_is_deterministic_and_well_formed(tmp_path):
    a = run.run(run.DEFAULT_JAR, tmp_path / "a", scale=0.03)
    b = run.run(run.DEFAULT_JAR, tmp_path / "b", scale=0.03)
    assert a == b
    for folder, *_ in run.RUNS:
        pa = cohort.bundle_paths(tmp_path / "a" / folder / "fhir")
        pb = cohort.bundle_paths(tmp_path / "b" / folder / "fhir")
        assert [p.name for p in pa] == [p.name for p in pb]
        for x, y in zip(pa, pb, strict=True):
            assert x.read_bytes() == y.read_bytes()
            assert b"ama-assn.org" not in x.read_bytes()  # no CPT system URI
    facts = (tmp_path / "a" / "facts.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(facts) == sum(max(1, round(n * 0.03)) for _, _, n, _ in run.RUNS)
    for line in facts:
        f = json.loads(line)
        assert str(build_modules.ONSET_START) <= f["onset"] <= f["requested_on"]
        assert f["requested_on"] <= "2026-10-15"
