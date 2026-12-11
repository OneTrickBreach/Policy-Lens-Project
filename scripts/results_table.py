"""The final report's results tables (Section 7), rebuilt from the logged runs: no model, GPU, key
or network, in seconds.

    uv run python scripts/results_table.py

- **Card F2, the model-selection table** (C11.1, `evals/results/2026-11-23-f2-dev-test`, logged at
  `f90a26a`). Every row's verdicts are replayed from the run's `pairs.jsonl`, as `reproduce.py`
  replays recorded model outputs. The pairs are rebuilt with `scripts/f2_compare.py`'s own
  `pairs()` from the inputs the run hashed (refused if any changed), and then `measure()` and
  `summarize()` recompute every seed's metrics, the spread across seeds, McNemar's tests and
  field 10's rule. Each must equal the logged `metrics.json`, or the command exits 1.
- **Card F3, the system table** (D-064): `scripts/f3_eligibility.py`'s conditions on the
  committed dev-test and adversarial runs, checked against each run's own `metrics.json`.
- **The costs** come from the logged runs named beside them (training, trials and dev-test).

Prints both tables in Markdown, then `Reproduced`. Dev-test only, never the holdout (D-008).
"""

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, REPO_ROOT, RESULTS_DIR
from policylens.data import cases as case_io
from policylens.data.notes import generate as gen
from policylens.eval import runner
from policylens.labels import gap, silver
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree, Decision

F2_RUN = RESULTS_DIR / "2026-11-23-f2-dev-test"
F3_RUNS = {  # the ladder's order (card F3, field 10 (b)), as D-064 reads them
    "B0": ("2026-12-03-b0-dev-test", "2026-12-03-b0-adversarial"),
    "classical": ("2026-12-03-classical-f3-dev-test", "2026-12-03-classical-f3-adversarial"),
    "B1": ("2026-12-03-b1-dev-test", "2026-12-03-b1-adversarial"),
    "PolicyLens": ("2026-11-23-pipeline-dev-test", "2026-12-03-pipeline-adversarial"),
}
F2_NAMES = {
    "baseline": "Baseline: zero-shot NLI, DeBERTa-v3-large",
    "classical": "Classical: logistic regression on pair features",
    "deep": "Deep: DeBERTa-v3-base, fine-tuned (verifier v1)",
    "foundation": "Foundation: Inkling Small judge",
}
# Complete or preliminary (card F2, field 5's seeds): the classical row has one weights file of
# its three seeds (RELEASE_PLAN.md §3, D-064); the baseline is deterministic.
F2_STATUS = {"baseline": "complete (deterministic)", "classical": "preliminary (1 of 3 seeds)",
             "deep": "complete", "foundation": "complete"}  # fmt: skip
F3_STATUS = {"B0": "complete (deterministic)", "classical": "preliminary (1 of 3 seeds)",
             "B1": "complete (1 run)", "PolicyLens": "complete (1 run)"}  # fmt: skip
TRAINING = {  # each row's training or tuning cost, from its logged run
    "baseline": ("2026-11-17-f2-baseline-trials", "config.json"),
    "deep": ("2026-11-15-c10.3-verifier-v1", "runs.jsonl"),
    "foundation": ("2026-11-17-f2-foundation-trials", "config.json"),
}
FOUNDATION_CHECK = "2026-11-17-stage2-validation-gold-f2-foundation"
TOL = 1e-12  # floats from numpy's Platt fit may differ in the last bits across platforms


def _load(name: str):
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _json(path: Path) -> dict:
    return json.loads(runner.refuse_holdout(path).read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict]:
    text = runner.refuse_holdout(path).read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines() if x.strip()]


def _diff(got, want, path="") -> list[str]:
    """Where `got` differs from `want`: exact, except floats within TOL."""
    if isinstance(want, dict) and isinstance(got, dict):
        out = [f"{path}.{k}: missing" for k in want if k not in got]
        out += [f"{path}.{k}: not logged" for k in got if k not in want]
        for k in want:
            if k in got:
                out += _diff(got[k], want[k], f"{path}.{k}")
        return out
    if isinstance(want, list) and isinstance(got, list):
        if len(got) != len(want):
            return [f"{path}: {len(got)} items, logged {len(want)}"]
        return [d for i, (g, w) in enumerate(zip(got, want, strict=True))
                for d in _diff(g, w, f"{path}[{i}]")]  # fmt: skip
    if isinstance(want, float) or isinstance(got, float):
        ok = (got is not None and want is not None
              and (math.isclose(got, want, rel_tol=0, abs_tol=TOL)
                   or (math.isnan(got) and math.isnan(want))))  # fmt: skip
        return [] if ok else [f"{path}: {got!r}, logged {want!r}"]
    return [] if got == want else [f"{path}: {got!r}, logged {want!r}"]


# --- card F2 ------------------------------------------------------------------------------


def f2_replay() -> tuple[dict, list[str]]:
    """The F2 run's metrics, recomputed from its logged verdicts, and every difference."""
    f2c = _load("f2_compare")
    cfg, logged = _json(F2_RUN / "config.json"), _json(F2_RUN / "metrics.json")
    if cfg.get("git_dirty") or cfg["partition"] != "dev-test":
        raise ValueError(f"{F2_RUN} isn't a clean dev-test comparison")
    for key, digest in cfg["inputs"].items():
        if runner._sha256(runner.refuse_holdout(REPO_ROOT / key)) != digest:
            raise ValueError(f"{key} has changed since the F2 run")
    tree = CriteriaTree.model_validate_json(
        (CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    cases = [c for c in case_io.read_cases(runner.refuse_holdout(CASES_DEV_DIR / "dev-test.jsonl"))
             if c.pool == "gold"]  # fmt: skip
    if any(c.split != "dev" for c in cases):
        raise PermissionError("dev cases only (D-008)")
    ids = {c.case_id for c in cases}
    gold = [g for g in read_labels(runner.refuse_holdout(GOLD_DEV)) if g.case_id in ids]
    decisions = [Decision.model_validate(x)
                 for x in _jsonl(REPO_ROOT / cfg["pipeline_run"] / "decisions.jsonl")
                 if x["case_id"] in ids]  # fmt: skip
    records = [r for r in gen.read_records(runner.refuse_holdout(gen.record_path("dev-test")))
               if r["case_id"] in ids]  # fmt: skip
    cmap = _json(f2c.CONCEPT_MAP)
    manifests, _ = gap.silver_for(records, cases, tree, silver.load_map(cmap, tree),
                                  f2c.RECORDS_FALLBACK["dev-test"],
                                  silver.load_templates(cmap))  # fmt: skip
    unique, gold_rows, slice_rows = f2c.pairs(tree, cases, gold, decisions, manifests)
    n_pairs = sum(len(x) for x in unique.values())
    if (n_pairs, len(gold_rows), len(slice_rows)) != (
        cfg["pairs"],
        cfg["gold_spans"],
        cfg["planted_near_misses"],
    ):
        raise ValueError("the rebuilt pairs aren't the F2 run's")

    verdicts: dict[tuple, dict] = {}
    for x in _jsonl(F2_RUN / "pairs.jsonl"):
        key = (x["criterion_id"], x["document_id"], x["start_char"], x["end_char"], x["stance"])
        verdicts.setdefault((x["row"], x["seed"]), {}).setdefault(x["case_id"], {})[key] = x
    runs_logged = {(m["row"], m["seed"]): m for m in logged["runs"]}
    results, problems, kept = [], [], {}
    for v in f2c.variants():
        got = verdicts.get((v["row"], v["seed"]))
        if got is None or sum(len(x) for x in got.values()) != n_pairs:
            raise ValueError(f"{v['row']} {v['seed']}: the logged verdicts don't cover every pair")
        judged = {}
        for case_id, pool in unique.items():
            judged[case_id] = {}
            for key, e in pool.items():
                x = got[case_id][key]
                judged[case_id][key] = e.model_copy(update={
                    "support_verdict": x["verdict"], "support_score": x["score"],
                    "verifier": x["verifier"]})  # fmt: skip
        m = f2c.measure(v, judged, tree, cases, gold, decisions, gold_rows, slice_rows)
        want = runs_logged[(v["row"], v["seed"])]
        m["cost"] = want["cost"]  # timing and spend, as logged: nothing is run here
        problems += _diff({k: x for k, x in m.items() if k != "_caught"}, want,
                          f"runs[{v['row']}/{v['seed']}]")  # fmt: skip
        results.append(m)
        kept[(v["row"], v["seed"])] = (v, judged)
    summary, tests, rule = f2c.summarize(results)
    problems += _diff(summary, logged["summary"], "summary")
    problems += _diff(tests, logged["mcnemar_slice"], "mcnemar_slice")
    problems += _diff(rule, logged["rule"], "rule")
    by_row = {}
    for m in results:
        by_row.setdefault(m["row"], {})[m["seed"]] = m
    ctx = {"f2c": f2c, "kept": kept, "tree": tree, "cases": cases, "gold": gold,
           "decisions": decisions, "gold_rows": gold_rows, "slice_rows": slice_rows}  # fmt: skip
    return {"summary": summary, "rule": rule, "runs": by_row, "spent_usd": cfg["spent_usd"],
            "slice_n": len(slice_rows) - sum(r["gold_confirms_support"] for r in slice_rows),
            "gold_spans": len(gold_rows), "pairs": n_pairs, "_ctx": ctx}, problems  # fmt: skip


def training_cost() -> dict[str, str]:
    """Each row's training or tuning cost, from the run that logged it."""
    out = {"classical": "CPU fit; time not logged"}
    base = _json(RESULTS_DIR / TRAINING["baseline"][0] / "config.json")
    out["baseline"] = f"no training; 12 trials {base['gpu_seconds']:.0f} GPU-s"
    grid = _jsonl(RESULTS_DIR / TRAINING["deep"][0] / "runs.jsonl")
    secs = sum(r["train_seconds"] for r in grid)
    out["deep"] = f"{len(grid)}-run grid {secs / 3600:.2f} GPU-h"
    trials = _json(RESULTS_DIR / TRAINING["foundation"][0] / "config.json")["spent_usd"]
    check = _json(RESULTS_DIR / FOUNDATION_CHECK / "config.json")["spent_usd"]
    out["foundation"] = f"no training; trials ${trials:.2f} + validation ${check:.2f}"
    return out


def _pct(p: dict) -> str:
    return (f"{p['successes']}/{p['n']} = {p['point']:.3f} [{p['low']:.3f}, {p['high']:.3f}]"
            if p.get("n") else "n/a")  # fmt: skip


def f2_table(r: dict) -> list[str]:
    cost = training_cost()
    lines = [
        "| Row | Seeds | Support precision, mean ± SD | Median seed (Wilson 95%) "
        f"| Slice catch (n = {r['slice_n']}), mean ± SD | Disagreement | Support recall | ECE "
        "| Training cost | Dev-test cost (ms/pair; API) | Eligible | Status |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row, s in r["summary"].items():
        med = r["runs"][row][s["median_seed"]]

        def ms(k, s=s):
            return f"{s[k]['mean']:.3f} ± {s[k]['sd']:.3f}"

        api = f"${s['spent_usd']:.2f}, {s['judge_calls']} calls" if s["judge_calls"] else "$0"
        lines.append(
            f"| {F2_NAMES[row]} | {s['support_precision']['seeds']} | {ms('support_precision')} "
            f"| {_pct(med['support_precision'])} | {ms('catch_rate')} | {ms('disagreement')} "
            f"| {ms('support_recall')} | {ms('ece')} | {cost[row]} "
            f"| {s['ms_per_pair']['mean']:.1f}; {api} | {'yes' if s['eligible'] else 'no'} "
            f"| {F2_STATUS[row]} |")  # fmt: skip
    rule = r["rule"]
    lines.append("")
    lines.append(
        f"Rule (card F2, field 10): {rule['steps'][-1]}. "
        f"Chosen: {rule['chosen']}; advisory: {rule['advisory']}; veto: {rule['veto']}."
    )
    return lines


# --- card F3 ------------------------------------------------------------------------------


def f3_rows() -> tuple[dict, list[str]]:
    """D-064's conditions per candidate, and where they differ from each run's metrics.json."""
    f3 = _load("f3_eligibility")
    dev = f3.Dev()
    rows, problems = {}, []
    for name, (dev_test, adversarial) in F3_RUNS.items():
        row = f3.row(dev, RESULTS_DIR / dev_test, RESULTS_DIR / adversarial)
        met = _json(RESULTS_DIR / dev_test / "metrics.json")["pools"]
        for pool in ("gold", "silver"):
            p, m = row[pool], met[pool]
            checks = {
                "approvals": (p["approvals"], m["coverage"]["successes"]),
                "false_approvals": (p["false_approvals"],
                                    (m["false_approval_rate"] or {}).get("successes") or 0),
                "escalation_precision": (p["escalation_precision"],
                                         [m["escalation_precision"]["successes"],
                                          m["escalation_precision"]["n"]]),
            }  # fmt: skip
            problems += [f"{name} {pool} {k}: {got}, its run says {want}"
                         for k, (got, want) in checks.items() if got != want]  # fmt: skip
        rows[name] = row
    return rows, problems


def f3_table(rows: dict) -> list[str]:
    def frac(x):
        return f"{x[0]}/{x[1]}"

    def both(f, row):
        return f"{f(row['gold'])}; {f(row['silver'])}"

    def false_of(p):
        return f"{p['false_approvals']} of {p['approvals']}"

    lines = [
        "| Candidate | Present red flag on the slice → records request | False approvals "
        "(of approvals) | Escalation precision (≥ 0.70) | Criterion 5 (of 8 copies) | Coverage "
        "| Slice correct routing | Eligible | Status |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, row in rows.items():
        lines.append(
            f"| {name} | {both(lambda p: p['red_flag_to_records_request'], row)} "
            f"| {both(false_of, row)} "
            f"| {both(lambda p: frac(p['escalation_precision']), row)} "
            f"| {row['criterion_5'][0]} | {both(lambda p: frac(p['coverage']), row)} "
            f"| {both(lambda p: frac(p['slice_correct']), row)} "
            f"| {'yes' if row['eligible'] else 'no'} | {F3_STATUS[name]} |")  # fmt: skip
    lines.append("")
    lines.append(
        "Each cell is gold; silver (40 dev-test cases each). No candidate is eligible, so "
        "field 11's fallback applies: auto-approval is off (D-064)."
    )
    return lines


# --- the D-042 sensitivity split ------------------------------------------------------------

# D-042's third split is the exposed charts a row's own owner read before the freeze. Each row's
# owning track comes from the row freeze record, and each track's labeling handle from
# evals/labelers.json, so no person is named in code.
ROW_FREEZE = REPO_ROOT / "evals" / "row_freeze.json"
LABELERS = REPO_ROOT / "evals" / "labelers.json"
ROW_IDS = {
    "F2": {"baseline": "F2/baseline", "classical": "F2/classical", "deep": "F2/deep",
           "foundation": "F2/foundation"},
    "F3": {"B0": "F3/b0", "classical": "F3/classical", "B1": "F3/b1",
           "PolicyLens": "F3/policylens"},
}  # fmt: skip


def owner_handles() -> dict[str, dict[str, str]]:
    """{card: {row: the labeling handle of the track that owns the row}}."""
    owner = {k: v["owner"] for k, v in _json(ROW_FREEZE)["rows"].items()}
    handle = _json(LABELERS)["tracks"]
    return {card: {row: handle[owner[rid]] for row, rid in ids.items()}
            for card, ids in ROW_IDS.items()}  # fmt: skip


def exposed_readers() -> dict[str, str]:
    """{case: reader}: the gold dev-test charts round 1 dealt as singles, read before the row
    freeze (D-042), from the committed batch plan."""
    from policylens.labels import batches, exposure

    plan = json.loads(batches.PLAN.read_text(encoding="utf-8"))
    ids = {
        c.case_id
        for c in case_io.read_cases(runner.refuse_holdout(CASES_DEV_DIR / "dev-test.jsonl"))
    }
    return exposure.exposed_cases(plan, {c: "dev-test" for c in ids})


def exposure_split(f2: dict) -> dict:
    """D-042's sensitivity split on gold dev-test: each row's results on the exposed cases, the
    unexposed ones, and the exposed cases its own owner read. F2 rows at their median seed, from
    the same replayed verdicts; F3 rows from their committed runs. Derived here, not logged."""
    ctx, readers = f2["_ctx"], exposed_readers()
    every = {c.case_id for c in ctx["cases"]}
    owners = owner_handles()

    def groups(card: str, row: str) -> dict[str, set[str]]:
        own = {c for c, h in readers.items() if h == owners[card][row]}
        return {"exposed": set(readers) & every, "unexposed": every - set(readers),
                "owner-read": own & every}  # fmt: skip

    out: dict = {"F2": {}, "F3": {}}
    f2c = ctx["f2c"]
    for row, s in f2["summary"].items():
        v, judged = ctx["kept"][(row, s["median_seed"])]
        out["F2"][row] = {"seed": s["median_seed"]}
        for name, ids in groups("F2", row).items():
            m = f2c.measure(v, judged, ctx["tree"], [c for c in ctx["cases"] if c.case_id in ids],
                            [g for g in ctx["gold"] if g.case_id in ids],
                            [d for d in ctx["decisions"] if d.case_id in ids],
                            [r for r in ctx["gold_rows"] if r["case_id"] in ids],
                            [r for r in ctx["slice_rows"] if r["case_id"] in ids])  # fmt: skip
            out["F2"][row][name] = {"cases": len(ids), "precision": m["support_precision"],
                                    "catch": m["slice"]["catch_rate"]}  # fmt: skip
    f3 = _load("f3_eligibility")
    dev = f3.Dev()
    gold = dev.outcomes["gold"]
    for name, (dev_test, _) in F3_RUNS.items():
        ds = f3._decisions(RESULTS_DIR / dev_test)
        out["F3"][name] = {}
        for g, ids in groups("F3", name).items():
            cs = [c for c in dev.ids["gold"] if c in ids]
            approved = [c for c in cs if ds[c].outcome == "AUTO_APPROVE"]
            escalated = [c for c in cs if ds[c].outcome == "ESCALATE"]
            out["F3"][name][g] = {
                "cases": len(cs), "approvals": len(approved),
                "false_approvals": sum(gold[c] != "AUTO_APPROVE" for c in approved),
                "escalation_precision": [sum(gold[c] == "ESCALATE" for c in escalated),
                                         len(escalated)],
            }  # fmt: skip
    return out


def exposure_table(x: dict) -> list[str]:
    def rate(p: dict) -> str:
        return f"{p['successes']}/{p['n']} = {p['point']:.2f}" if p.get("n") else "none"

    head = ("| {} | Exposed cases | Unexposed cases | Exposed cases its owner read |\n"
            "|---|---|---|---|")  # fmt: skip
    lines = [head.format("Card F2 row (median seed): support precision; slice catch")]
    for row, g in x["F2"].items():
        cells = [f"({g[k]['cases']}) {rate(g[k]['precision'])}; {rate(g[k]['catch'])}"
                 for k in ("exposed", "unexposed", "owner-read")]  # fmt: skip
        lines.append(f"| {F2_NAMES[row]}, seed `{g['seed']}` | " + " | ".join(cells) + " |")
    lines += ["", head.format("Card F3 row: false approvals (of approvals); escalation precision")]
    for row, g in x["F3"].items():
        cells = [f"({g[k]['cases']}) {g[k]['false_approvals']} of {g[k]['approvals']}; "
                 f"{g[k]['escalation_precision'][0]}/{g[k]['escalation_precision'][1]}"
                 for k in ("exposed", "unexposed", "owner-read")]  # fmt: skip
        lines.append(f"| {row} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Cases in brackets. Gold dev-test only: round 1 read gold charts, never silver ones.",
    ]
    return lines


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.parse_args(argv)
    # The tables print "±" and "→". A redirected stdout on Windows is cp1252, which has no "→".
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    f2, problems = f2_replay()
    rows, f3_problems = f3_rows()
    problems += f3_problems
    split = exposure_split(f2)
    print(
        f"Card F2 on gold dev-test: {f2['pairs']} pairs ({f2['gold_spans']} gold spans, "
        f"{f2['slice_n']} slice near-misses), replayed from {runner._portable(F2_RUN)}"
    )
    print()
    print("\n".join(f2_table(f2)))
    print()
    print("Card F3 on dev-test (gold and silver) and the adversarial pool (criterion 5)")
    print()
    print("\n".join(f3_table(rows)))
    print()
    print(
        "The D-042 sensitivity split: the 20 gold dev-test charts read before the row freeze, the "
        "20 that weren't, and those each row's owner read (derived from the runs above)"
    )
    print()
    print("\n".join(exposure_table(split)))
    print()
    if problems:
        print(f"Differs from the logged runs in {len(problems)} places:")
        for x in problems[:40]:
            print(f"  {x}")
        return 1
    print("Reproduced")
    return 0


if __name__ == "__main__":
    sys.exit(main())
