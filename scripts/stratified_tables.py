"""B11.1: stratified tables on gold dev-test, from card F2's committed comparison.

    uv run --no-sync python scripts/stratified_tables.py \\
        --f2-run evals/results/2026-11-23-f2-dev-test --name b11.1-stratified-dev-test

Reads only committed files, and scores nothing: every verdict comes from the F2 run's
`pairs.jsonl`, at each row's median seed (its `metrics.json`). The pairs are rebuilt with
`scripts/f2_compare.py`'s own `pairs()` from the inputs that run hashed, and the script refuses
any input whose SHA-256 differs from the run's record. Each row's overall catch rate,
disagreement and support recall must equal the run's before any table is written.

Three outcomes, each split by subgroup (age band, sex, red flag in gold), the evidence's location
and difficulty (`policylens/labels/strata.py`):
- **slice catch rate:** the 35 planted near-misses not judged ENTAILED (card F2, field 6),
  by injection and template family, by age band and by sex within family, and by family for
  each of deep's seeds (the median seed is the table's column; the deployed one may differ);
- **disagreement:** gating gold spans where the row's verdict and the person's support label
  differ (C9.3), by the injection of the planted span each matches;
- **support recall:** gating gold-ENTAILED spans judged ENTAILED, and the spans on a
  near-miss template by what they are (stance, planted role, template family).

Writes evals/results/<date>-<name>/: config.json and metrics.json (counts and rates, no text).
Dev-test only, never the holdout (D-008).
"""

import argparse
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, RESULTS_DIR
from policylens.data import cases as case_io
from policylens.data.notes import generate as gen
from policylens.eval import runner
from policylens.eval.derive import resolve
from policylens.labels import gap, silver, strata
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree, Decision

ROWS = ("baseline", "classical", "deep", "foundation")
SUBGROUPS = ("age band", "sex", "red flag (gold)")
CROSS = "age band × template family"  # is an age gap the families' mix?
CROSS_SEX = "sex × template family"  # and a sex gap?
SLICE_FACTORS = (*SUBGROUPS, "evidence location", "injection", "template family", CROSS,
                 CROSS_SEX)  # fmt: skip
NEAR_MISS_KIND = "near-miss span"
SPAN_FACTORS = (*SUBGROUPS, "evidence location", "injection")


def _f2_compare():
    path = Path(__file__).with_name("f2_compare.py")
    spec = importlib.util.spec_from_file_location("f2_compare", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def _checked(path: Path, recorded: dict) -> Path:
    """The path, once its bytes are those the F2 run hashed."""
    key = runner._portable(path)
    if key not in recorded:
        raise ValueError(f"{key} isn't among the F2 run's inputs")
    if runner._sha256(runner.refuse_holdout(path)) != recorded[key]:
        raise ValueError(f"{key} has changed since the F2 run")
    return path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--f2-run", type=Path, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    a = p.parse_args(argv)
    now = datetime.now(UTC)
    out = runner.refuse_holdout(a.out / f"{now.date().isoformat()}-{a.name}")
    if out.exists():
        print(f"{out} exists; pick another name", file=sys.stderr)
        return 1
    f2c = _f2_compare()
    run = runner.refuse_holdout(a.f2_run)
    cfg, met = (json.loads((run / f).read_text(encoding="utf-8"))
                for f in ("config.json", "metrics.json"))  # fmt: skip
    if cfg.get("git_dirty") or cfg["partition"] != "dev-test":
        raise ValueError(f"{run} isn't a clean dev-test comparison")
    recorded = cfg["inputs"]
    tree_path = _checked(CRITERIA_DIR / "criteria_tree.v1.json", recorded)
    cases_path = _checked(CASES_DEV_DIR / "dev-test.jsonl", recorded)
    prun = Path(cfg["pipeline_run"])
    decisions_path = _checked(prun / "decisions.jsonl", recorded)
    records_path = _checked(gen.record_path("dev-test"), recorded)
    _checked(GOLD_DEV, recorded)
    _checked(f2c.CONCEPT_MAP, recorded)

    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    cases = [c for c in case_io.read_cases(cases_path) if c.pool == "gold"]
    if any(c.split != "dev" for c in cases):
        raise PermissionError("dev cases only (D-008)")
    ids = {c.case_id for c in cases}
    gold = [g for g in read_labels(GOLD_DEV) if g.case_id in ids]
    decisions = [Decision.model_validate(x) for x in _jsonl(decisions_path) if x["case_id"] in ids]
    records = [r for r in gen.read_records(records_path) if r["case_id"] in ids]
    cmap = json.loads(f2c.CONCEPT_MAP.read_text(encoding="utf-8"))
    manifests, _ = gap.silver_for(records, cases, tree, silver.load_map(cmap, tree),
                                  f2c.RECORDS_FALLBACK["dev-test"],
                                  silver.load_templates(cmap))  # fmt: skip
    _, gold_rows, slice_rows = f2c.pairs(tree, cases, gold, decisions, manifests)
    if (len(gold_rows), len(slice_rows)) != (cfg["gold_spans"], cfg["planted_near_misses"]):
        raise ValueError("the rebuilt pairs aren't the F2 run's")

    median = {r: met["summary"][r]["median_seed"] for r in ROWS}
    deep_seeds = [x["seed"] for x in met["runs"] if x["row"] == "deep"]
    verdict = {(x["row"], x["seed"], x["case_id"], x["criterion_id"], x["document_id"],
                x["start_char"], x["end_char"], x["stance"]): x["verdict"]
               for x in _jsonl(run / "pairs.jsonl")
               if median.get(x["row"]) == x["seed"] or x["row"] == "deep"}  # fmt: skip
    by_case = {c.case_id: c for c in cases}
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    labels = resolve(gold)
    groups = {c.case_id: strata.subgroups(c, labels) for c in cases}
    planted = {(m.case_id, mc.criterion_id): mc.planted for m in manifests for mc in m.criteria}

    def item(case_id: str, key: tuple) -> dict:
        return {"case_id": case_id, **groups[case_id],
                "evidence location": strata.location(by_case[case_id], key[1]),
                "entailed": {r: verdict[(r, median[r], case_id, *key)] == "ENTAILED"
                             for r in ROWS},
                "deep seeds": {s: verdict[("deep", s, case_id, *key)] == "ENTAILED"
                               for s in deep_seeds}}  # fmt: skip

    near = []
    for s in slice_rows:
        if s["gold_confirms_support"]:
            continue
        nm = next(x for x in planted[(s["case_id"], s["criterion_id"])]
                  if x.role == "NEAR_MISS" and (x.span.document_id, x.span.start_char,
                                                x.span.end_char) == s["key"][1:4])  # fmt: skip
        it = {**item(s["case_id"], s["key"]), **strata.near_miss_difficulty(nm)}
        near.append(
            {
                **it,
                CROSS: f"{it['age band']} / {it['template family']}",
                CROSS_SEX: f"{it['sex']} / {it['template family']}",
            }
        )
    spans = []
    for g in gold_rows:
        if not g["gates"]:
            continue
        doc, start, end = g["key"][1:4]
        span = next(e.span for e in labels[(g["case_id"], g["criterion_id"])].evidence
                    if (e.span.document_id, e.span.start_char, e.span.end_char, e.stance)
                    == (doc, start, end, g["stance"]))  # fmt: skip
        diff = strata.span_difficulty(span, planted.get((g["case_id"], g["criterion_id"]), []),
                                      texts[doc])  # fmt: skip
        here = planted.get((g["case_id"], g["criterion_id"]), [])
        kind = (strata.near_miss_kind(span, g["stance"], here, texts[doc])
                if diff == "NEAR_MISS" else None)  # fmt: skip
        spans.append(
            {
                **item(g["case_id"], g["key"]),
                "injection": diff,
                "gold": g["gold"],
                NEAR_MISS_KIND: kind,
            }
        )
    recall_spans = [s for s in spans if s["gold"] == "ENTAILED"]

    def caught(it, r):
        return not it["entailed"][r]

    def disagrees(it, r):
        return it["entailed"][r] != (it["gold"] == "ENTAILED")

    def recalled(it, r):
        return it["entailed"][r]

    outcomes = {
        "slice_catch_rate": (near, caught, SLICE_FACTORS, ("slice", "catch_rate")),
        "disagreement": (spans, disagrees, SPAN_FACTORS, ("disagreement",)),
        "support_recall": (recall_spans, recalled, SPAN_FACTORS, ("support_recall",)),
    }  # fmt: skip
    tables = {}
    for name, (items, outcome, factors, path) in outcomes.items():
        overall = strata.table([{**it, "all": "all"} for it in items], "all", ROWS, outcome)["all"]
        for r in ROWS:
            logged = next(x for x in met["runs"] if x["row"] == r and x["seed"] == median[r])
            for k in path:
                logged = logged[k]
            got = overall["rows"][r]
            if (got["successes"], got["n"]) != (logged["successes"], logged["n"]):
                raise ValueError(f"{name}, {r}: {got['successes']}/{got['n']} isn't the run's "
                                 f"{logged['successes']}/{logged['n']}")  # fmt: skip
        tables[name] = {
            "overall": overall,
            "by": {f: strata.table(items, f, ROWS, outcome) for f in factors},
        }

    def caught_by_seed(it, s):
        return not it["deep seeds"][s]

    seeds_all = strata.table([{**it, "all": "all"} for it in near], "all", deep_seeds,
                             caught_by_seed)["all"]  # fmt: skip
    for s in deep_seeds:
        logged = next(x for x in met["runs"] if x["row"] == "deep" and x["seed"] == s)
        got, want = seeds_all["rows"][s], logged["slice"]["catch_rate"]
        if (got["successes"], got["n"]) != (want["successes"], want["n"]):
            raise ValueError(f"deep {s}: the slice catch rate isn't the run's")
    tables["slice_catch_rate"]["deep_seeds"] = {
        "overall": seeds_all,
        "by": {"template family": strata.table(near, "template family", deep_seeds,
                                               caught_by_seed)},
    }  # fmt: skip
    nm_spans = [s for s in recall_spans if s[NEAR_MISS_KIND] is not None]
    tables["support_recall"]["near_miss_spans"] = strata.table(nm_spans, NEAR_MISS_KIND, ROWS,
                                                               recalled)  # fmt: skip

    ages = {}
    for c in cases:
        age, _ = strata.age_sex(c)
        band = strata.age_band(age)
        lo, hi = ages.get(band, (age, age))
        ages[band] = (min(lo, age), max(hi, age))
    files = [run / "config.json", run / "metrics.json", run / "pairs.jsonl", tree_path,
             cases_path, GOLD_DEV, decisions_path, records_path, f2c.CONCEPT_MAP]  # fmt: skip
    config = {
        "task": "B11.1: stratified tables on gold dev-test, from card F2's comparison",
        "created_at": now.isoformat(), "git_sha": git_sha(), "git_dirty": runner._dirty(),
        "inputs": {runner._portable(f): runner._sha256(f) for f in files},
        "f2_run": runner._portable(run), "partition": "dev-test", "cases": len(cases),
        "median_seeds": median, "deep_seeds": deep_seeds, "small_below": strata.SMALL,
        "age_bands": {b: {"min": lo, "max": hi} for b, (lo, hi) in sorted(ages.items())},
        "not_measurable": ["race"],
    }  # fmt: skip
    out.mkdir(parents=True)
    for name, data in (("config.json", config), ("metrics.json", tables)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, (items, *_rest) in outcomes.items():
        print(f"{name}: {len(items)} pairs in {len({i['case_id'] for i in items})} cases")
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
