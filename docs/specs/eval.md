# Evaluation harness (C7.2, C9.1)

`policylens/eval/` turns a system's decisions into the PLAN.md §11.1 numbers. Track C owns the metric definitions (evaluation steward), and A or B review them.

```bash
uv run python scripts/run_eval.py b0 --tree <criteria_tree.vN.json> --cases <dev cases.jsonl> \
    --red-flags-file <red_flags.vN.json> --gold <gold dev.jsonl> [--silver <silver dev.jsonl>] \
    [--adversarial <adversarial_dev.jsonl>] [--unblinded <handle>] [--manifests <manifests.jsonl>] \
    --rules <b0_rules.vN.json> --name b0-dev
uv run python scripts/run_eval.py b1 ... [--extraction-role extraction_fast] --name b1-dev [--yes]
```

One of `--red-flags-file` or `--red-flags` is required. Either names the tree's red-flag leaves for §5 rule 3 (D-021), because the tree schema can't mark them yet. The file is Track A's `red_flags.vN.json` (PLAN.md §7.4), and it is refused when its `tree_version` isn't the tree's. `--red-flags` lists the IDs by hand. Give it no IDs only for a tree that has no red flags.

Each label pool has its own flag: `--gold`, `--silver` and `--adversarial` (B10.1's copies, `data/gold/adversarial_dev.jsonl`). While D-033 stands, every run with gold labels passes `--unblinded <Track C's handle>` (see "Gold outcomes"). `scripts/retrieval_ablation.py` takes `--unblinded` too.

**The scored adversarial pool (B10.1).** A run with adversarial labels or adversarial-pool cases leaves out the copies in `data/gold/adversarial_dropped.json`. That list comes from Track B's `labels/adversarial_pool.py` (`dropped()`): each copy whose gold-derived outcome isn't its transform's expected one. The runner leaves them out right after the cases are read, before anything is decided, so those copies are neither run nor scored. Their labels drop out with them, with or without `--pool`. The list is one of the run's `inputs`, with its SHA-256, and `config.json`'s `adversarial_dropped` names the copies left out. Without the list, such a run is refused, rather than scoring every copy. Other runs never read it, so their configs are unchanged. On the committed pool, `--pool adversarial` runs 35 of the 42 copies and keeps 350 of the 420 labels.

**From the committed files as they are (`--pool`, E9.3).** `--pool silver` runs only that pool's cases from `--cases`, and keeps each label file to the run's cases. So `--cases data/cases/dev/validation.jsonl --pool silver --silver data/gold/silver_dev.jsonl` scores validation's silver pool with no hand-made subset. `config.json` records the pools and, per label file, how many labels it kept of how many it read. A label for a case in the run still has to match its pool. Labels for a pool the run doesn't keep are refused. Without `--pool`, nothing changes: every case runs, and a label for a case outside the run is refused. The baselines' current runs, and the one command that rebuilds them, are in [`docs/reproducing.md`](../reproducing.md).

## What a run writes

Each run goes to `evals/results/<date>-<name>/` and is never written over:
- **`config.json`:** the system, the SHA-256 of every input file, the git commit, and `git_dirty` (whether the tree had uncommitted changes). Also the tree's `tree_sha256` and `tree_frozen_on` (null for v0), the red flags, the `unblinded` annotators, and the models and prompt versions. Since E9.3 it also records the pools, the labels kept, the seed (`repro.seed_everything`, run at the start of every run), and the environment: Python, OS, machine, CPUs, the `uv.lock` hash, and the GPU where PyTorch is installed. A run with the adversarial pool also records `adversarial_dropped`, the copies it left out (above).
- **`decisions.jsonl`:** one `Decision` per case.
- **`trace.jsonl`:** what the extraction calls did for each case: failed or not, the problems with each answer, the candidates, how many stage 1 rejected, and whether they came from the cache. Since C9.1 it also records the case's `seconds` and `cost_usd`.
- **`metrics.json`:** the metrics, one block per label pool, plus `cost_and_latency` for the run. Gold and silver are never merged.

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
| `span_validity` | cited spans that stage 1 confirms again, in their own case ÷ cited spans. 1.00 by construction. A repeated decision for a case is refused, so its spans can't count twice |

**What counts for `evidence_recall`.**
- **Gold spans.** Only the spans labelled `ENTAILED`, on the resolved label of each (case, criterion). A near-miss isn't evidence, and three annotators count once.
- **A span is recovered** when the system's result for that criterion holds a stage-1-verified span, of either stance, in the same document, that:
  - covers at least half of the gold quote, at **any** occurrence of it. Copy-forward text repeats sentences, and stage 1 places an offset-less quote at its first occurrence;
  - stays within the sentences or lines the gold quote sits in, or else lies at least a quarter on the gold quote. So citing the sentence that holds a short gold phrase counts (B0 and B1 both cite whole sentences), and citing a whole note doesn't.
- **A known limit.** When annotators agree on a status, only the spans of the one resolved first are used (above). Another annotator's extra spans are ignored, not unioned, so the 30 shared cases should have their spans reconciled at agreement time (B7.2).

Every proportion carries a Wilson 95% interval.

## The rest of §11.1 (C9.1)

Each pool's block also holds these, and the run holds cost and latency. Inter-annotator agreement is Track B's (`labels/`).

| Metric | Definition | Target |
|---|---|---|
| `support_precision` | `ENTAILED` verdicts from a real stage-2 verifier that a gold span confirms ÷ those verdicts | ≥ 0.95 |
| `refuting_citation_precision` | `REFUTES` spans shown to reviewers (verified and `ENTAILED`, whatever verified them) that a gold span confirms ÷ those spans | report |
| `near_miss_catch_rate` | planted near-misses that reached stage 2 and weren't accepted ÷ those that reached it. Silver only, with `--manifests` | report |
| `near_misses_planted` | every planted near-miss, reached or not, reported beside the catch rate, so a low citation rate isn't hidden by its denominator. Silver only, with `--manifests` | report |
| `escalation_precision` | escalated cases whose gold-derived outcome is `ESCALATE` ÷ escalated cases | ≥ 0.70 |
| `red_flag_false_holds` | clear red-flag cases the system didn't auto-approve ÷ clear red-flag cases | report |
| `cost_and_latency` | per case: total and mean cost in dollars; mean, median and p95 (nearest rank) seconds | report |

- **A gold span confirms a system span** when it sits on the resolved label of the same (case, criterion), with the same stance, is labeled `ENTAILED`, and is matched as in `evidence_recall`. A citation where gold cites nothing for that criterion is unconfirmed.
- **"Real stage-2 verifier"** means every verifier but a baseline's (`baseline:`, D-025), the onset-date check included (D-043). B0 and B1 accept their own spans, so their support precision has no denominator. Their refutations still count for refuting-citation precision, because a reviewer sees them.
- **Near-misses.** A near-miss is a planted span with role `NEAR_MISS` in Track B's manifests. It reached stage 2 when the result for its criterion holds a stage-1-verified span, judged by a real verifier, that covers it as in `evidence_recall`. It's caught when none of those is `ENTAILED`.
- **Escalation precision goes through the tree.** A nurse was needed when gold's own §5 walk escalates: every satisfying path is blocked by a `NOT_MET`, `NEEDS_JUDGMENT` or judgment-typed leaf (rule 2), or a red flag is in doubt (rule 3). Counting any such leaf anywhere would make the metric 1.0 by construction, since tree v1's judgment leaf C13 is in every case.
  - **So it is narrower than §11.1's wording** ("gold has an unmet, judgment, or conflicting criterion"). An escalated case whose gold outcome is `INSUFFICIENT_DOCUMENTATION` counts against it, even with a `NOT_MET` leaf on some path. Another path is still open, and only its missing records stop it (Track B's C9.1 review, issue #15).
- **A clear red-flag case** is one where gold marks a red-flag leaf `MET` and gold's outcome is `AUTO_APPROVE` (D-021). A red flag with, say, no signed order should still be held, so holding it isn't a false hold.
- **Cost and latency** come from the trace. Each case's line now records `seconds` (wall clock, cache hits included) and `cost_usd` (what its paid calls were charged; free calls cost $0). One line per case: a repeated case is refused. The runner and read 2 also pass their cases, so a case that crashed and wasn't logged is refused rather than dropping out of the mean.

## The CI gate, stage 2's check, and the holdout reads (Phase 4)

- **C9.2, the CI eval gate:** 20 gold validation cases replayed from recorded model outputs, failing on span validity below 1.00 or a drop of more than 0.03 in evidence recall or support precision (`docs/specs/eval-gate.md`, D-046).
- **C9.3, stage 2 against gold support labels:** `policylens/eval/stage2.py` and `scripts/validate_stage2.py`. Stage 2's verdict on every gold span, with disagreement, false acceptance and false rejection. Over 10% makes stage 2 advisory (D-047).
- **C9.4, the holdout reads:** `policylens/eval/holdout.py`, the only code that opens the holdout, and `scripts/holdout_read.py`, which the evaluation steward runs by hand (`docs/specs/holdout-read.md`).

## The row freeze record (`row_freeze.py`)

The experiment cards' "By people" rule says each row owner freezes their row before any more dev-test gold is labeled, and before dev-test is scored (Track B's D-042). Track C, as evaluation steward, records the freeze in **`evals/row_freeze.json`**.

```bash
uv run python -m policylens.eval.row_freeze add --row F2/deep --owner track-c <file> ...
uv run python -m policylens.eval.row_freeze check
```

- **One entry per card row.** Each entry holds the row's owner (a track), the day it froze, and the SHA-256 of every file that makes the row: rules, word lists, prompts, features, settings. The rows and owners are the cards':

  | Card | Rows (owner) |
  |---|---|
  | F1 | `rules` (C), `classical` (B), `llm_draft` (A) |
  | F2 | `baseline` (A), `classical` (B), `deep` (C), `foundation` (C) |
  | F3 | `b0` (A), `classical` (B), `b1` (C), `policylens` (C) |

- **Owners freeze one row at a time,** each with `add`, in their own PR. Re-freezing a row replaces its entry. A row can't be frozen by another track, and a file outside the repository or in the holdout is refused.
- **`complete()` opens round 2b:** every row is in the record, and no frozen file has changed since. Track B's `labels.batches` calls it in place of a file-exists check.
- **`check()` runs in CI.** A frozen file that changes, or is deleted, fails the build until its owner re-freezes the row on purpose. So a row can't drift after the freeze.
- **At the freeze, each owner also runs Track B's leak check** (`policylens/labels/exposure.py`) on the files they froze.

**The files of the rows Track C built.** A row freezes once its settings are chosen on validation, and those settings' files join its list then. Shared plumbing (`schemas/`, `verify/span.py`, the LLM client and cache) isn't in any row: changing it changes every row, so it needs every owner's OK. `decide/` is in `F3/policylens`'s list: its confidence and operating point are PolicyLens's own (D-055), and its tree walk, which every system shares, can't then change without a re-freeze.

| Row (owner) | Files (all under `policylens/`) | Freezes after |
|---|---|---|
| `F3/b0` (A) | `baselines/b0_keywords.py`, `baselines/rules/b0_rules.v2.json`, `verify/temporal.py`, `retrieval/chunk.py` | Track A's review of B0 v2 |
| `F2/baseline` (A) | `verify/support.py`, `verify/nli.py`, `verify/temporal.py`, `local_models.py` | its 12 validation trials (C11.1) choose the hypothesis template, context width and verdict mapping |
| `F2/foundation` (C) | `verify/judge.py` (its 12 prompt versions and the chosen one), `verify/judge_examples.v1.json`, `verify/support.py`, `llm/models.py`; outside `policylens/`, `scripts/f2_foundation_trials.py` (the items, score and rule) and `evals/results/2026-11-17-f2-foundation-trials/selection.json` | **frozen Nov 17**, after its 12 prompt trials (C11.1, brought forward; the judge at fp4, D-057), with their `selection.json` (`judge-v1-brief-k3`) |
| `F3/b1` (C) | `baselines/b1_naive.py`, `extract/spans.py`, `retrieval/bm25.py`, `retrieval/chunk.py`, `retrieval/hybrid.py`, `llm/models.py` | **frozen Nov 17**, on `extraction_fast` (D-057) |
| `F3/policylens` (C) | `pipeline.py`, `retrieval/{chunk,bm25,dense,fuse,rerank,hybrid}.py`, `extract/spans.py`, `verify/{support,nli,temporal}.py`, `decide/{aggregate,confidence,thresholds}.py`, `llm/models.py`, `local_models.py` | **frozen Nov 17**, after C10.1–C10.3 and D-056's gating: the operating point with it (D-055). Re-frozen Nov 18 at `aggregate.py` (#53) and `thresholds.py` (other rows' points moved to their own files); PolicyLens's settings and point are unchanged |
| `F1/rules` (C) | `criteria/rules_draft.py`, `criteria/rules/f1_rules.json` | **frozen Nov 3**, after 2 validation trials (`docs/specs/f1-rules.md`) |
| `F2/deep` (C) | `train/{verifier_data,finetune}.py`, `verify/{support,nli}.py`; outside `policylens/`, `scripts/train_verifier.py` and the grid's `selection.json` (`evals/results/2026-11-15-c10.3-verifier-v1/`), which names the checkpoint by its weights' hash. The weights aren't in git (D-056) | **frozen Nov 17**, the checkpoint archived as Release `verifier-v1` (D-056) |

For example, `F3/b0`, once Track A has reviewed B0 v2:

```bash
uv run python -m policylens.eval.row_freeze add --row F3/b0 --owner track-a \
    policylens/baselines/b0_keywords.py policylens/baselines/rules/b0_rules.v2.json \
    policylens/verify/temporal.py policylens/retrieval/chunk.py
```

## Other rows' models: the hooks (`plugins.py`, Nov 15; revised after Track B's review)

Track B's classical rows on cards F2 and F3 live in Track B's own modules. Track C's scripts load them by import path, `package.module:factory`, so neither track edits the other's files.
- **Code:** only factories inside `policylens` load, so a run's commit names the code that made it.
- **The weights file is required:** `--classical-arg`, `--scorer-arg`. The factory is called with it. The hook names the model `<its name>@<12 hex of the file's SHA-256>`, as a C10.3 checkpoint is named, so decisions and operating points are tied to those exact weights.
- **What the run records:** the file's SHA-256 joins the inputs, and config.json records the hook under `plugin`. Other systems' configs are unchanged.

- **F3, a per-case system:** `run_eval.py classical --classical <spec> --classical-arg <file>` (`baselines/classical.py`).
  - The model has a `name` (`classical…`) and `read(chart, tree)`. It returns, per leaf, `Reading`s: a span, its stance, whether the model accepts it, and its predicted probability for that verdict.
  - It gets a `Chart` (case ID, request date, documents), never the case's pool or generator (`tests/test_blindness.py`).
  - The hook runs stage 1 on every span. An accepted span is ENTAILED under `baseline:<name>@<hash>` (D-025), so stage-2 metrics leave it out. A span the model doesn't accept is NOT_ENTAILED, so the leaf needs judgment (D-054). No reading means NOT_DOCUMENTED.
  - **The margin is the model's.** The hook applies none: `accepted` is the model's call. Card F3 sets the margin for red-flag leaves only: a red flag whose two likeliest classes are closer than a margin set on validation is uncertain, and an uncertain red flag escalates (D-021). A row that applies it to other leaves records that as a deviation in its write-up.
  - **Confidence is card F3's for this row** (`classical-confidence-v1`): the lowest predicted probability on the approval path. That is the lowest score among the accepted readings on the satisfying path's MET leaves, and 0 with no satisfying path. It is not B0's typed share, so F3's calibration (ECE) cell is the classical row's own.
  - **The Decision** comes from `decide`'s tree walk and routing, then rule 5 at the model's recorded threshold (its row's file in `policylens/operating_points/`, keyed by `baseline:<name>@<hash>`). Card F3 makes this one threshold procedure for every scored row. With no point recorded, nothing approves.
- **F2, a stage-2 scorer:** `validate_stage2.py --scorer <spec> --scorer-arg <file>` (C9.3's measurement, no GPU), and `run_eval.py pipeline --scorer <spec> --scorer-arg <file>` in place of the pinned NLI model.
  - It is an `NLIScorer`: a `name` (`classical…`) and `probs(pairs)`, one row of the three NLI labels per (premise, claim) pair.
  - `verify.nli.CheckedScorer` holds it to that on every call: three labels, each in [0, 1], summing to 1.
  - **Its name** is `classical…@<hash>`. So it can't pass for the pinned model or a C10.3 checkpoint, whose names have other forms, nor take their operating points. Its own point, once recorded under that name, applies to PolicyLens run with it (D-055).
  - **The stance isn't a feature.** The scorer sees plain NLI pairs, and the verdict table applies the stance after it, as for DeBERTa. Card F2 lists the stance among the classical model's features, which this interface can't carry. The row's write-up records that.
- **Tools the rows share with C10.3.** `train.verifier_data.training_pairs(..., seed=s)` gives the same pairs and hard negatives the deep row trained on. `train.finetune.scores` and `select(runs, simpler=...)` apply the same selection rule, with the row's own tie-break key ("simpler first"). None of these needs torch.
- **Curves and points.** `scripts/risk_coverage.py --scorer <spec> --scorer-arg <file>` (F2: PolicyLens with that scorer) or `--classical <spec> --classical-arg <file>` (F3). Each draws the row's curve on validation's silver and gold pools, with D-055's rule, no GPU and the same code as PolicyLens's. The curve is committed, and the point goes into the row's own file, `policylens/operating_points/<row>.json`, under config.json's `verifier` (format in that folder's README). The row freezes that file with its other files. PolicyLens's own points stay in `decide/thresholds.py`, frozen with `F3/policylens`. So recording another row's point changes no file of F3/policylens's, and `thresholds.row_points` refuses any file that names one of PolicyLens's points (Track B and Track C, Nov 18). `tests/decide/test_thresholds.py` checks that every recorded point equals its curve.
- **Who logs the runs.** The row's owner, from a clean commit (the run records `git_dirty`), into `evals/results/` with a row in its README, by pull request. Another track reviews and merges, since no owner merges their own result (card F3, table note). Before the row freeze, validation only. Runs made elsewhere, or on a tree with changes, are checks, not results.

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
