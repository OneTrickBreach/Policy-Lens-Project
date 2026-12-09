"""C11.1: card F2's comparison on gold dev-test, every row on the same pairs (fields 4 to 10).

    POLICYLENS_MAX_SPEND_USD=3 uv run --no-sync python scripts/f2_compare.py \\
        --pipeline-run evals/results/<date>-pipeline-dev-test --name f2-dev-test --yes

Track C machine (the NLI rows run on the GPU). The frozen rows (row freeze, Nov 19) are taken
from their logged validation runs, so each runs as it was checked: the scorer, its weights'
hash, its context width, template and mapping, and the judge's prompt version.
- **Rows and seeds:** baseline (zero-shot DeBERTa-v3-large, deterministic, 1 run); classical
  (the frozen logistic regression, one weights file, 1 run); deep (C10.3's three seeds);
  foundation (the Inkling judge: 3 runs of 3 samples, each run with its own sample indexes
  and seeds, so the cache never returns one run's draws for another).
- **Pairs, on the 40 gold dev-test cases** (field 4):
  - *pipeline spans:* every stage-1-verified quote in `--pipeline-run`'s decisions (the
    frozen retrieval and extraction). Support precision is `metrics.support_precision` on
    them, each row's verdicts in place of the run's;
  - *gold spans:* every span of the settled gold labels. Disagreement with the person's
    support label and support recall (the share of gold-ENTAILED spans judged ENTAILED) are
    on gating leaves, as C9.3 measures them; calibration uses every scored gold span;
  - *slice:* every near-miss the generator planted (`labels/gap.silver_for` on the generation
    records), with the stance it invites (SUPPORTS). A near-miss the settled gold confirms as
    real support is a label error, counted apart and kept out of the catch rate.
- **Calibration** (field 8): Platt scaling fit on the row's own validation gold spans, then
  ECE and Brier on the dev-test gold spans. Spans the onset check reads by code are left out.
- **The rule** (field 10) is applied by `eval/f2.py` at each row's median seed by slice catch
  rate. It reports what the card's rule gives on these numbers; the decision record is the
  team's.

Writes evals/results/<date>-<name>/: config.json, metrics.json and pairs.jsonl (IDs, offsets,
verdicts and scores, never text). Dev-test only, never the holdout (D-008).
"""

import argparse
import gc
import json
import sys
import time
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

from policylens import decide
from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, MANIFESTS_DIR, RESULTS_DIR
from policylens.data import cases as case_io
from policylens.data.notes import generate as gen
from policylens.eval import f2, metrics, runner, stage2
from policylens.eval.derive import resolve
from policylens.eval.wilson import wilson
from policylens.labels import gap, silver
from policylens.labels.agreement import read_labels
from policylens.llm import spend
from policylens.schemas import CriteriaTree, CriterionType, Decision, Evidence
from policylens.verify import judge, support
from policylens.verify.temporal import too_recent

VALIDATION = {  # each row's logged C9.3 check on settled gold validation, one per seed
    "baseline": ["2026-11-17-stage2-validation-gold-f2-baseline-claim-w1-argmax"],
    "classical": ["2026-11-16-stage2-validation-gold-classical-f2"],
    "deep": ["2026-11-15-stage2-validation-gold-verifier-v1",
             "2026-11-15-stage2-validation-gold-verifier-v1-s20261031",
             "2026-11-15-stage2-validation-gold-verifier-v1-s20261032"],
    "foundation": ["2026-11-17-stage2-validation-gold-f2-foundation"],
}  # fmt: skip
FOUNDATION_RUNS = 3
CONCEPT_MAP = MANIFESTS_DIR / "concept_map.v1.json"
PARTITIONS = ("dev-test", "validation")  # validation: a check that the harness matches C9.3
# Validation's generation records predate the date field (as for dev silver, labels/gap.py)
RECORDS_FALLBACK = {"validation": date(2026, 10, 30), "dev-test": None}


def _key(e: Evidence) -> tuple:
    return (e.criterion_id, e.span.document_id, e.span.start_char, e.span.end_char, e.stance)


def _unchecked(criterion_id: str, span, stance: str) -> Evidence:
    return Evidence(criterion_id=criterion_id, span=span, stance=stance, span_verified=True,
                    support_verdict="UNCHECKED", support_score=None, verifier=None)  # fmt: skip


def _json(path: Path) -> dict:
    return json.loads(runner.refuse_holdout(path).read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict]:
    text = runner.refuse_holdout(path).read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines() if x.strip()]


# --- the rows ---------------------------------------------------------------------------


def variants() -> list[dict]:
    """One entry per (row, seed or run): its validation run and how to build its scorer."""
    out = []
    for row, runs in VALIDATION.items():
        for run in runs:
            folder = RESULTS_DIR / run
            cfg = _json(folder / "config.json")
            if row == "foundation":
                for r in range(FOUNDATION_RUNS):
                    out.append({"row": row, "seed": f"run{r}", "validation": folder,
                                "version": cfg["version"], "run": r})  # fmt: skip
            else:
                st = cfg["stage2"]
                seed = (Path(st["checkpoint"]["path"]).name.rsplit("-", 1)[-1]
                        if "checkpoint" in st else "only")  # fmt: skip
                out.append({"row": row, "seed": seed,
                            "validation": folder, "stage2": st})  # fmt: skip
    return out


def nli_scorer(st: dict):
    """The scorer a validation run recorded, checked to be the same model and weights."""
    from policylens.verify.nli import DebertaNLI, load_scorer, weights_sha256

    if "plugin" in st:
        arg = Path(st["plugin"]["arg"])
        if runner._sha256(arg) != st["plugin"]["arg_sha256"]:
            raise ValueError(f"{arg} isn't the weights file the row was checked with")
        scorer = load_scorer(st["plugin"]["spec"], arg)
    elif "checkpoint" in st:
        path = Path(st["checkpoint"]["path"])
        if weights_sha256(path) != st["checkpoint"]["weights_sha256"]:
            raise ValueError(f"{path}'s weights aren't the ones the row was checked with")
        scorer = DebertaNLI(checkpoint=path)
    else:
        scorer = DebertaNLI()
    if scorer.name != st["scorer"]:
        raise ValueError(f"scorer {scorer.name} isn't the validated {st['scorer']}")
    return scorer


def judge_case(evidence: list[Evidence], tree, case, prompt, run: int, tree_hash: str, client=None):
    """The judge's verdicts on one case's pairs, as `verify_support_judge` reads them, with
    run `run`'s samples (indexes 3r..3r+2; seeds as the frozen row draws them, offset by
    3r). Onset spans are read by code (D-043). Returns the evidence and the samples."""
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    docs = {d.document_id: d for d in case.documents}
    by_code = {i for i, e in enumerate(evidence)
               if leaves[e.criterion_id].type == CriterionType.TEMPORAL
               and too_recent(e.span, docs[e.span.document_id], case.requested_on)}  # fmt: skip
    to_judge = [i for i in range(len(evidence)) if i not in by_code]
    sub = [evidence[i] for i in to_judge]
    items, item_of = judge.items_for(sub, tree, case, support.F2_NEIGHBORS)
    samples = []
    if items:
        base = run * judge.SAMPLES
        samples = [
            judge.judge_sample(case, items, sample_index=base + i,
                               temperature=None if i == 0 else judge.SAMPLE_TEMPERATURE,
                               seed=None if i == 0 else base + i, tree_sha256=tree_hash,
                               version=prompt, client=client)
            for i in range(judge.SAMPLES)
        ]  # fmt: skip
    failed = bool(samples) and all(s.failed for s in samples)
    out = list(evidence)
    for i in by_code:
        verdict, score = support.onset_verdict(evidence[i].stance)
        out[i] = evidence[i].model_copy(update={"support_verdict": verdict,
                                                "support_score": score,
                                                "verifier": support.ONSET_CHECK})  # fmt: skip
    for j, i in enumerate(to_judge):
        if failed or j not in item_of:
            continue
        labels = [s.labels.get(item_of[j]) for s in samples]
        verdict, score = judge.combine(evidence[i].stance, labels, judge.SAMPLES)
        out[i] = evidence[i].model_copy(update={
            "support_verdict": verdict, "support_score": score,
            "verifier": judge.verifier_id(judge.SAMPLES, prompt.version)})  # fmt: skip
    return out, samples


# --- the pairs ----------------------------------------------------------------------------


def pairs(tree, cases, gold_labels, decisions, manifests):
    """Per case, the distinct pairs to score, and what each set needs to read them back."""
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    labels = resolve(gold_labels)
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    unique: dict[str, dict[tuple, Evidence]] = defaultdict(dict)
    gold_rows, slice_rows = [], []
    for (case_id, criterion_id), g in labels.items():
        for e in g.evidence:
            ev = _unchecked(criterion_id, e.span, e.stance)
            unique[case_id].setdefault(_key(ev), ev)
            gold_rows.append({"case_id": case_id, "criterion_id": criterion_id, "key": _key(ev),
                              "gates": leaves[criterion_id].type not in decide.ALWAYS_ESCALATE,
                              "stance": e.stance, "gold": e.support,
                              "annotator": g.annotator})  # fmt: skip
    for d in decisions:
        for r in d.criterion_results:
            for e in r.evidence:
                if e.span_verified:
                    ev = _unchecked(e.criterion_id, e.span, e.stance)
                    unique[d.case_id].setdefault(_key(ev), ev)
    for m in manifests:
        for mc in m.criteria:
            for p in mc.planted:
                if p.role != "NEAR_MISS":
                    continue
                ev = _unchecked(mc.criterion_id, p.span, "SUPPORTS")
                unique[m.case_id].setdefault(_key(ev), ev)
                g = labels.get((m.case_id, mc.criterion_id))
                text = texts[p.span.document_id]
                real = any(x.support == "ENTAILED" and x.stance == "SUPPORTS"
                           and (metrics._recovered(x.span, [p.span], text)
                                or metrics._recovered(p.span, [x.span], text))
                           for x in (g.evidence if g else []))  # fmt: skip
                slice_rows.append({"case_id": m.case_id, "criterion_id": mc.criterion_id,
                                   "key": _key(ev), "template_id": p.template_id,
                                   "gold_confirms_support": real})  # fmt: skip
    return unique, gold_rows, slice_rows


# --- measuring one variant ------------------------------------------------------------------


def _calibration(judged, gold_rows, validation: Path, discrete: bool) -> dict:
    val = [r for r in _jsonl(validation / "spans.jsonl")
           if r["score"] is not None and r["verifier"] != support.ONSET_CHECK]  # fmt: skip
    ab = f2.platt_fit([r["score"] for r in val], [r["gold"] == "ENTAILED" for r in val])
    test = [(judged[r["case_id"]][r["key"]], r["gold"] == "ENTAILED") for r in gold_rows]
    test = [(e.support_score, y) for e, y in test
            if e.support_score is not None and e.verifier != support.ONSET_CHECK]  # fmt: skip
    raw, ys = [s for s, _ in test], [y for _, y in test]
    cal = f2.platt_apply(ab, raw)
    groups = raw if discrete else None
    return {"platt": {"a": ab[0], "b": ab[1], "fit_on": len(val)}, "n": len(test),
            "ece": f2.ece(cal, ys, groups), "brier": f2.brier(cal, ys),
            "ece_raw": f2.ece(raw, ys, groups), "brier_raw": f2.brier(raw, ys)}  # fmt: skip


def measure(v, judged, tree, cases, gold_labels, decisions, gold_rows, slice_rows) -> dict:
    rows = []
    for r in gold_rows:
        e = judged[r["case_id"]][r["key"]]
        rows.append({**{k: r[k] for k in ("case_id", "criterion_id", "gates", "stance", "gold",
                                          "annotator")},
                     "verdict": e.support_verdict, "score": e.support_score,
                     "verifier": e.verifier})  # fmt: skip
    c9 = stage2.summarize(rows)["gating_leaves"]
    gating_true = [r for r in rows if r["gates"] and r["gold"] == "ENTAILED"]
    recall = wilson(sum(r["verdict"] == "ENTAILED" for r in gating_true), len(gating_true))
    redone = []
    for d in decisions:
        results = []
        for r in d.criterion_results:
            ev = [judged[d.case_id][_key(e)] if e.span_verified else e for e in r.evidence]
            results.append(r.model_copy(update={"evidence": ev}))
        redone.append(d.model_copy(update={"criterion_results": results}))
    precision = metrics.support_precision(redone, gold_labels, cases)
    cal = _calibration(judged, gold_rows, v["validation"], v["row"] == "foundation")
    near = [r for r in slice_rows if not r["gold_confirms_support"]]
    caught = [judged[r["case_id"]][r["key"]].support_verdict != "ENTAILED" for r in near]
    catch = wilson(sum(caught), len(caught))
    return {
        "row": v["row"], "seed": v["seed"],
        "support_precision": runner._proportion(precision),
        "disagreement": c9["disagreement"], "false_acceptance": c9["false_acceptance"],
        "false_rejection": c9["false_rejection"], "gold_spans_gating": c9["spans"],
        "support_recall": runner._proportion(recall),
        "calibration": cal,
        "slice": {"catch_rate": runner._proportion(catch),
                  "label_errors": sum(r["gold_confirms_support"] for r in slice_rows),
                  "planted": len(slice_rows)},
        "_caught": caught,
    }  # fmt: skip


def summarize(results: list[dict]) -> tuple[dict, dict, dict]:
    """Across each row's seeds: the summary, McNemar's tests on the slice and field 10's rule,
    from `measure`'s results (each with its `cost`). `scripts/results_table.py` replays it."""
    summary, eligibility, caught = {}, {}, {}
    for row in [r for r in f2.ORDER if any(m["row"] == r for m in results)]:
        mine = {m["seed"]: m for m in results if m["row"] == row}
        med = f2.median_seed({s: m["slice"]["catch_rate"]["point"] for s, m in mine.items()})
        mm = mine[med]
        el = f2.eligible(mm["support_precision"]["low"], mm["disagreement"]["point"],
                         mm["support_recall"]["point"], mm["calibration"]["ece"])  # fmt: skip
        eligibility[row], caught[row] = el["eligible"], mm["_caught"]

        def across(*path, mine=mine):
            vals = []
            for m in mine.values():
                for k in path:
                    m = m[k]
                vals.append(m)
            return f2.spread(vals)

        summary[row] = {
            "median_seed": med, **el,
            "support_precision": across("support_precision", "point"),
            "catch_rate": across("slice", "catch_rate", "point"),
            "disagreement": across("disagreement", "point"),
            "support_recall": across("support_recall", "point"),
            "ece": across("calibration", "ece"),
            "brier": across("calibration", "brier"),
            "ms_per_pair": across("cost", "ms_per_pair"),
            "judge_calls": sum(m["cost"]["judge_calls"] for m in mine.values()),
            "spent_usd": round(sum(m["cost"]["spent_usd"] for m in mine.values()), 6),
        }  # fmt: skip
    rows_present = list(summary)
    tests = {f"{x} vs {y}": f2.mcnemar(caught[x], caught[y])
             for i, x in enumerate(rows_present) for y in rows_present[i + 1:]}  # fmt: skip
    return summary, tests, f2.apply_rule(eligibility, caught)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pipeline-run", type=Path, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    p.add_argument("--partition", choices=PARTITIONS, default="dev-test")
    p.add_argument("--rows", nargs="+", choices=list(VALIDATION), default=list(VALIDATION))
    p.add_argument("--yes", action="store_true", help="allow the judge's paid calls")
    a = p.parse_args(argv)
    now = datetime.now(UTC)
    out = runner.refuse_holdout(a.out / f"{now.date().isoformat()}-{a.name}")
    if out.exists():
        print(f"{out} exists; pick another name", file=sys.stderr)
        return 1
    tree_path = CRITERIA_DIR / "criteria_tree.v1.json"
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    runner.check_frozen(tree, None, runner.FROZEN)
    tree_hash = decide.tree_sha256(tree)
    cases_path = CASES_DEV_DIR / f"{a.partition}.jsonl"
    cases = [c for c in case_io.read_cases(runner.refuse_holdout(cases_path)) if c.pool == "gold"]
    if any(c.split != "dev" for c in cases):
        raise PermissionError("dev cases only (D-008)")
    ids = {c.case_id for c in cases}
    gold_labels = [g for g in read_labels(runner.refuse_holdout(GOLD_DEV)) if g.case_id in ids]
    run_dir = runner.refuse_holdout(a.pipeline_run)
    run_cfg = _json(run_dir / "config.json")
    if run_cfg["system"] != "pipeline" or run_cfg.get("git_dirty"):
        raise ValueError(f"{run_dir} isn't a clean pipeline run")
    decisions = [Decision.model_validate(x) for x in _jsonl(run_dir / "decisions.jsonl")
                 if x["case_id"] in ids]  # fmt: skip
    if {d.case_id for d in decisions} != ids:
        raise ValueError("the pipeline run doesn't hold every gold dev-test case")
    records_path = gen.record_path(a.partition)
    records = [r for r in gen.read_records(runner.refuse_holdout(records_path))
               if r["case_id"] in ids]  # fmt: skip
    cmap = _json(CONCEPT_MAP)
    leaf_map, templates = silver.load_map(cmap, tree), silver.load_templates(cmap)
    manifests, _ = gap.silver_for(records, cases, tree, leaf_map, RECORDS_FALLBACK[a.partition],
                                  templates)  # fmt: skip
    unique, gold_rows, slice_rows = pairs(tree, cases, gold_labels, decisions, manifests)
    n_pairs = sum(len(x) for x in unique.values())
    todo = [v for v in variants() if v["row"] in a.rows]
    calls = sum(1 for v in todo if v["row"] == "foundation") * len(unique) * judge.SAMPLES
    print(f"{len(cases)} gold {a.partition} cases, {n_pairs} distinct pairs ({len(gold_rows)} gold "
          f"spans, {len(slice_rows)} planted near-misses); {len(todo)} row runs; up to {calls} "
          f"paid judge calls, cap ${spend.max_spend_from_env():.2f}", flush=True)  # fmt: skip
    if calls and not a.yes:
        print("Paid calls: rerun with --yes.")
        return 2
    by_case = {c.case_id: c for c in cases}
    prompts = {pr.version: pr for pr in judge.prompt_versions()}
    results, pair_rows = [], []
    for v in todo:
        start, spent0 = time.perf_counter(), spend.PROCESS_BUDGET.spent
        judged, failed_cases, n_calls = {}, 0, 0
        scorer = nli_scorer(v["stage2"]) if v["row"] != "foundation" else None
        for case_id, pool in unique.items():
            ev = list(pool.values())
            if scorer is not None:
                st = v["stage2"]
                done = support.verify_support(ev, tree, by_case[case_id], scorer,
                                              neighbors=st["neighbors"],
                                              template=st.get("template", "claim"),
                                              mapping=st.get("mapping", "argmax"))  # fmt: skip
            else:
                done, samples = judge_case(ev, tree, by_case[case_id], prompts[v["version"]],
                                           v["run"], tree_hash)  # fmt: skip
                n_calls += len(samples)
                failed_cases += bool(samples) and all(s.failed for s in samples)
            judged[case_id] = {_key(e): e for e in done}
        seconds = time.perf_counter() - start
        m = measure(v, judged, tree, cases, gold_labels, decisions, gold_rows, slice_rows)
        m["cost"] = {"seconds": round(seconds, 1),
                     "ms_per_pair": round(1000 * seconds / n_pairs, 2),
                     "judge_calls": n_calls, "failed_cases": failed_cases,
                     "spent_usd": round(spend.PROCESS_BUDGET.spent - spent0, 6),
                     "scorer": scorer.name if scorer is not None else
                     judge.verifier_id(judge.SAMPLES, v["version"])}  # fmt: skip
        results.append(m)
        for case_id, got in judged.items():
            for k, e in got.items():
                pair_rows.append({"row": v["row"], "seed": v["seed"], "case_id": case_id,
                                  "criterion_id": k[0], "document_id": k[1], "start_char": k[2],
                                  "end_char": k[3], "stance": k[4],
                                  "verdict": e.support_verdict, "score": e.support_score,
                                  "verifier": e.verifier})  # fmt: skip
        print(f"{v['row']} {v['seed']}: precision {m['support_precision']['point']:.3f} "
              f"(low {m['support_precision']['low']:.3f}), catch "
              f"{m['slice']['catch_rate']['point']:.3f}, disagreement "
              f"{m['disagreement']['point']:.3f}, "
              f"recall {m['support_recall']['point']:.3f}, ECE {m['calibration']['ece']:.3f}; "
              f"{seconds:.0f}s", flush=True)  # fmt: skip
        del scorer
        gc.collect()
        try:
            import torch

            torch.cuda.empty_cache()
        except ImportError:
            pass
    summary, tests, rule = summarize(results)
    for m in results:
        m.pop("_caught")
    files = [tree_path, cases_path, GOLD_DEV, run_dir / "config.json", run_dir / "decisions.jsonl",
             records_path, CONCEPT_MAP, judge.EXAMPLES_PATH]  # fmt: skip
    files += sorted({v["validation"] / "spans.jsonl" for v in todo})
    config = {
        "task": "C11.1: card F2's comparison on gold dev-test (results presentation, Nov 24)",
        "created_at": now.isoformat(), "git_sha": git_sha(), "git_dirty": runner._dirty(),
        "tree_version": tree.tree_version, "tree_sha256": tree_hash,
        "inputs": {runner._portable(f): runner._sha256(f) for f in files},
        "partition": a.partition, "pipeline_run": runner._portable(run_dir),
        "cases": len(cases), "pairs": n_pairs,
        "gold_spans": len(gold_rows), "planted_near_misses": len(slice_rows),
        "rows": {r: VALIDATION[r] for r in a.rows}, "foundation_runs": FOUNDATION_RUNS,
        "spent_usd": round(spend.PROCESS_BUDGET.spent, 6),
    }  # fmt: skip
    result = {"summary": summary, "mcnemar_slice": tests, "rule": rule, "runs": results}
    out.mkdir(parents=True)
    for name, data in (("config.json", config), ("metrics.json", result)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "pairs.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n"
                                             for r in pair_rows), encoding="utf-8",
                                     newline="\n")  # fmt: skip
    print(json.dumps({"rule": rule, "spent_usd": config["spent_usd"]}, indent=1))
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
