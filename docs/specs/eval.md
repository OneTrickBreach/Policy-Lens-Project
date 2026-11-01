# Evaluation harness (C7.2)

`policylens/eval/` turns a system's decisions into the PLAN.md §11.1 numbers. Track C owns the metric definitions (evaluation steward), and A or B review them.

```bash
uv run python scripts/run_eval.py b0 --tree <criteria_tree.vN.json> --cases <dev cases.jsonl> \
    --red-flags-file <red_flags.vN.json> --gold <gold dev.jsonl> [--silver <silver dev.jsonl>] \
    [--adversarial <adversarial_dev.jsonl>] [--unblinded <handle>] \
    --rules <b0_rules.vN.json> --name b0-dev
uv run python scripts/run_eval.py b1 ... [--extraction-role extraction_fast] --name b1-dev [--yes]
```

One of `--red-flags-file` or `--red-flags` is required. Either names the tree's red-flag leaves for §5 rule 3 (D-021), because the tree schema can't mark them yet. The file is Track A's `red_flags.vN.json` (PLAN.md §7.4), and it is refused when its `tree_version` isn't the tree's. `--red-flags` lists the IDs by hand. Give it no IDs only for a tree that has no red flags.

Each label pool has its own flag: `--gold`, `--silver` and `--adversarial` (B10.1's copies, `data/gold/adversarial_dev.jsonl`). While D-033 stands, every run with gold labels passes `--unblinded <Track C's handle>` (see "Gold outcomes"). `scripts/retrieval_ablation.py` takes `--unblinded` too.

## What a run writes

Each run goes to `evals/results/<date>-<name>/` and is never written over:
- **`config.json`:** the system, the SHA-256 of every input file, the git commit, and `git_dirty` (whether the tree had uncommitted changes). Also the tree's `tree_sha256` and `tree_frozen_on` (null for v0), the red flags, the `unblinded` annotators, and the models and prompt versions.
- **`decisions.jsonl`:** one `Decision` per case.
- **`trace.jsonl`:** what B1's extraction call did for each case: failed or not, the problems with its answer, the candidates, how many stage 1 rejected, and whether it came from the cache.
- **`metrics.json`:** the metrics, one block per label pool. Gold and silver are never merged.

## Guard rails

- **Dev only (D-008, §11.3).** Before anything is opened, written or scored, the runner refuses:
  - a path into a folder named `holdout`, or a file whose name contains "holdout". This applies to every input, the output folder and the run name. Run names are letters, digits, `.`, `_` and `-` only;
  - a file that *is* a holdout label file under another name, such as a hard link or renamed path. The check compares file identity with `os.path.samefile` and never opens the holdout file;
  - a case whose `split` isn't `dev`.

  Holdout reads go through `eval/holdout.py` (C9.4), run by the evaluation steward.
- **Frozen trees only (D-032).** A tree past v0 runs only as Track A froze it:
  - `data/criteria/frozen.json` must hold an entry for its version;
  - the tree must hash to that entry (`decide.tree_sha256`, the hash in every run's `Provenance`);
  - the red flags must be the ones frozen with it, since the hash doesn't cover them. The retrieval ablation decides no outcome and passes no red flags, so it skips this last check.

  v0 predates the freeze and runs without a record. The check comes before any case is decided or any LLM call is made.
- **Pools stay apart.** Each label pool is scored only on the cases whose `PARequest.pool` it names, and must label every one of them. So silver labels passed as `--gold` are refused, and a pool case with no labels is an error rather than a smaller denominator.
- **No silent drops.** The outcome metrics need exactly one decision per labeled case. A case the pipeline crashed on stays in the denominator, so a crash can't raise a score.
- **LLM calls.** B1 makes one free call per uncached case, plus retries when the model errors. The script refuses more than 20 cases without `--yes`.

## Gold outcomes (`derive.py`, D-007)

Labels are criterion-level only. A case's gold outcome is the §5 tree walk (`decide.status_outcome`) run on its gold statuses:
- A `JUDGMENT` or `UNRESOLVABLE` leaf counts as `NEEDS_JUDGMENT` whatever its label says, so a case is `AUTO_APPROVE`-eligible only through automatable leaves.
- Gold evidence is confirmed by a person, so a gold `MET` needs no span check.
- **Rule 3 (D-021)** applies with the same `red_flags` as the system's. A doubtful red flag in gold derives `ESCALATE`, never a records request. Without that, the evaluation would score the system's own D-021 violation as correct.
- **Several labels for one criterion** (the 30 triple-labeled cases) resolve as follows:
  - The adjudicated label wins.
  - Otherwise, if every annotator agrees on the status, the label of the annotator whose name sorts first is used, so the spans don't depend on file order.
  - A blind annotator comes before an `--unblinded` one (D-033: Track C's labeler saw the validation manifests). The shared cases' spans then come from a blind labeler whenever their spans weren't reconciled.
  - An unblinded annotator's label is still used where nobody else labeled that criterion, as on a single-labeled case. Each pool's metrics then count those labels as `labels_from_unblinded`.
  - An unadjudicated status disagreement is an error, never a silent pick.
- **Errors.** A missing leaf label is an error. So is a label for a node that isn't a leaf.

## Metrics implemented now

| Metric | Definition |
|---|---|
| `coverage` | auto-approved ÷ cases |
| `false_approval_rate` | auto-approved cases whose gold outcome isn't `AUTO_APPROVE` ÷ auto-approved |
| `decision_accuracy` | per gold outcome class (and overall): cases the system put in that class ÷ cases of that class |
| `evidence_recall` | per criterion (and overall): gold spans recovered ÷ gold spans. See the matching rules below |
| `span_validity` | cited spans that stage 1 confirms again, in their own case ÷ cited spans. 1.00 by construction |

**What counts for `evidence_recall`.**
- **Gold spans.** Only the spans labelled `ENTAILED`, on the resolved label of each (case, criterion). A near-miss isn't evidence, and three annotators count once.
- **A span is recovered** when the system's result for that criterion holds a stage-1-verified span, of either stance, in the same document, that:
  - covers at least half of the gold quote, at **any** occurrence of it. Copy-forward text repeats sentences, and stage 1 places an offset-less quote at its first occurrence;
  - stays within the sentences or lines the gold quote sits in, or else lies at least a quarter on the gold quote. So citing the sentence that holds a short gold phrase counts (B0 and B1 both cite whole sentences), and citing a whole note doesn't.
- **A known limit.** When annotators agree on a status, only the spans of the one resolved first are used (above). Another annotator's extra spans are ignored, not unioned, so the 30 shared cases should have their spans reconciled at agreement time (B7.2).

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

`uv run python scripts/fixture_smoke.py` runs B0 and B1 on them through the runner and writes `evals/results/env/<date>-pipeline-fixture-smoke.json`. It records the commit and whether the tree was clean, so the numbers can be reproduced. The Oct 29 record is from commit `e8af739`, clean, with B1's 7 calls served from the cache. It's an environment check, not a result:

| | Outcomes right | Gold spans recalled | False approvals |
|---|---|---|---|
| B0 | 5/7 | 16/18 | 1/5 (the contradiction) |
| B1 | 6/7 | 16/18 | 1/5 (the contradiction) |
