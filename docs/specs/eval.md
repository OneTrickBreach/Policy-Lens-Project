# Evaluation harness (C7.2)

`policylens/eval/` turns a system's decisions into the PLAN.md §11.1 numbers. Track C owns the metric definitions (evaluation steward), and A or B review them.

```bash
uv run python scripts/run_eval.py b0 --tree <criteria_tree.vN.json> --cases <dev cases.jsonl> \
    --gold <gold dev.jsonl> [--silver <silver dev.jsonl>] --rules <b0_rules.vN.json> --name b0-dev
uv run python scripts/run_eval.py b1 ... --name b1-dev [--yes]
```

## What a run writes

Each run goes to `evals/results/<date>-<name>/` and is never written over:
- **`config.json`:** the system, the SHA-256 of every input file, the git commit, and `git_dirty` (whether the tree had uncommitted changes), plus the models and prompt versions.
- **`decisions.jsonl`:** one `Decision` per case.
- **`trace.jsonl`:** what B1's extraction call did for each case: failed or not, the problems with its answer, the candidates, how many stage 1 rejected, and whether it came from the cache.
- **`metrics.json`:** the metrics, one block per label pool. Gold and silver are never merged.

## Guard rails

- **Dev only.** Two checks, both before anything is opened or scored (D-008, §11.3):
  - a path whose file name contains "holdout", or that runs through a folder named `holdout`, is refused;
  - a case whose `split` isn't `dev` is refused.

  Holdout reads go through `eval/holdout.py` (C9.4), run by the evaluation steward.
- **No silent drops.** The outcome metrics need exactly one decision per labeled case. A case the pipeline crashed on stays in the denominator, so a crash can't raise a score.
- **LLM calls.** B1 makes one free call per uncached case. The script refuses more than 20 without `--yes`.

## Gold outcomes (`derive.py`, D-007)

Labels are criterion-level only. A case's gold outcome is the §5 tree walk (`decide.status_outcome`) run on its gold statuses:
- A `JUDGMENT` or `UNRESOLVABLE` leaf counts as `NEEDS_JUDGMENT` whatever its label says, so a case is `AUTO_APPROVE`-eligible only through automatable leaves.
- Gold evidence is confirmed by a person, so a gold `MET` needs no span check.
- **Several labels for one criterion** (the 30 triple-labeled cases) resolve as follows: the adjudicated label wins; otherwise the shared status, if every annotator agrees. An unadjudicated disagreement is an error, never a silent pick.
- **Errors.** A missing leaf label is an error. So is a label for a node that isn't a leaf.

## Metrics implemented now

| Metric | Definition |
|---|---|
| `coverage` | auto-approved ÷ cases |
| `false_approval_rate` | auto-approved cases whose gold outcome isn't `AUTO_APPROVE` ÷ auto-approved |
| `decision_accuracy` | per gold outcome class (and overall): cases the system put in that class ÷ cases of that class |
| `evidence_recall` | per criterion (and overall): gold spans recovered ÷ gold spans. Recovered means the result for that criterion holds a stage-1-verified span, of either stance, in the same document, covering at least half of the gold quote at **any** occurrence of it (copy-forward repeats sentences; stage 1 places an offset-less quote at its first occurrence) |
| `span_validity` | cited spans that stage 1 confirms again, in their own case ÷ cited spans. 1.00 by construction |

Every proportion carries a Wilson 95% interval. The others in §11.1 are signatures with their definitions in `metrics.py`, completed in C9.1:
- support precision;
- near-miss catch rate;
- refuting-citation precision;
- escalation precision;
- red-flag false holds;
- cost and latency.

## Fixtures

`tests/fixtures/pipeline.py` is a small synthetic world for running everything before real data exists:
- a made-up 3-leaf policy and tree;
- 7 hand-written dev cases, each exercising one difficulty: a clean approval, a near-miss, a negated red flag, a red flag, a silent chart, copy-forward text, a contradiction;
- their gold labels and B0 rules.

`uv run python -m tests.fixtures.pipeline <dir>` writes them as files. They are test data and are never reported as results.

`evals/results/env/2026-10-29-pipeline-fixture-smoke.json` records one run of B0 and B1 on them, with the real free extraction model. It's an environment check, not a result:

| | Outcomes right | Gold spans recalled | False approvals |
|---|---|---|---|
| B0 | 5/7 | – | 1/5 (the contradiction) |
| B1 | 6/7 | 16/18 | 1/5 (the contradiction) |
