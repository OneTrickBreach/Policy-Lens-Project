# PolicyLens

**Reading payer policy against the patient chart, and showing its work.**

PolicyLens is a decision-support system for prior authorization of lumbar spine MRI. It turns a public Medicare coverage policy into a tree of checkable criteria. For each criterion, it cites the exact sentence in the patient's chart that decides it. Every citation is checked twice: first that the quote exists word for word, then that it actually supports the criterion.

The system returns one of three outcomes:
- `AUTO_APPROVE`;
- `ESCALATE`, to a human reviewer;
- `INSUFFICIENT_DOCUMENTATION`, with a list of what's missing.

**It never denies.** Only a human can, and only on an escalated case. **For now it doesn't approve either:** no candidate met the rule the team fixed in advance on dev-test, so auto-approval is off, and every case goes to a nurse or gets a records request ([D-064](docs/decisions/D-064-card-f3-no-candidate-eligible.md)).

CS6170 AI Capstone · Northeastern University · Fall 2026

> **Status (Dec 9, 2026), Week 14 of 14.**
> - **Built:** the criteria tree (frozen v1), the synthetic data, the gold and silver labels, the baselines, the full pipeline with its fine-tuned verifier, the metric suite and CI gate, and the review report, deployed (below).
> - **Decided:** stage 2 is advisory and auto-approval is off (D-064). The headline is escalation quality and citation accuracy (Amendment 4, [D-065](docs/decisions/D-065-amendment-4-headline.md)).
> - **Done:** holdout read 2 (Dec 4), under its pre-registration ([`evals/preregistration/read-2.md`](evals/preregistration/read-2.md)), with its results in `evals/results/2026-12-04-read-2/`; the Dec 8 showcase (tag `week13-demo`).
> - **Now:** the final report (Dec 15, tag `final-report`). Its records are [`MODEL_CARD.md`](MODEL_CARD.md), [`RELEASE_PLAN.md`](RELEASE_PLAN.md), [`MONITORING.md`](MONITORING.md) and [`THREAT_MODEL.md`](THREAT_MODEL.md).
>
> [`PLAN.md`](PLAN.md) has the week-by-week plan and who does what.

## See it

The review report, on 40 synthetic cases: https://policylens.icyriver-f9328f3b.northcentralus.azurecontainerapps.io. It scales to zero, so the first page takes a few seconds.
- **Each case** shows its recommendation, every rule's policy clause, and each quote in its chart with its two checks apart.
- **A reviewer can override a rule,** with a reason. The override goes into a review log and changes no decision.
- **To run it locally:** `uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-25-stage2-ablation-validation-silver-advisory`, then open http://127.0.0.1:8000/ ([`docs/specs/review-report.md`](docs/specs/review-report.md)).
- **The Dec 8 demo** (tag `week13-demo`) serves the dev-test split (the out-of-sample test split), with the frozen pipeline (verifier v1, stage 2 advisory). Its storyboards' cases are the team's walkthrough, not the acceptance checks: for those, the originator picks the cases on the day, unseen ([`docs/demo.md`](docs/demo.md)). From a clean checkout, after `uv sync --locked`:
  - the two storyboards' cases: `uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-25-stage2-ablation-dev-test-advisory`, then open http://127.0.0.1:8000/;
  - the rollback: the validation cases above as Week 11's gated system decided them, `--run evals/results/2026-11-25-stage2-ablation-validation-silver-gate --port 8001`, beside the advisory run above on `--port 8002`;
  - on the Track C machine only, with the models and the extractor's cached answers: add `--extra track-c` and `--live`, and set `POLICYLENS_LLM_OFFLINE=1`, to decide a case live (`POST /cases/{case_id}/decide`, [`docs/specs/api.md`](docs/specs/api.md)). A case with no cached answer can't be decided offline (the call fails), so show its logged decision instead.

## Reproduce the baseline

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) (CI uses 0.8.13). It installs Python 3.12 for you.

```bash
git clone https://github.com/OneTrickBreach/Policy-Lens-Project.git
cd Policy-Lens-Project
uv sync --locked
uv run python scripts/reproduce.py
```

- **What it needs:** `uv sync --locked` downloads the pinned packages (the network, once). The command itself takes a few seconds, with no GPU, no API key and no `.env`.
- **What it does:**
  - it checks the Python version, the data version and the split;
  - it runs B0, B1 and the PolicyLens pipeline on the smoke subset: validation's 40 silver-labeled cases, then its 40 gold-labeled cases. B1 and the pipeline replay their recorded model outputs;
  - it compares each run with its logged run: the same inputs, models and lock file, every decision, and every number but the timing.
- **What it prints:** one line per check, each system's headline numbers with the logged run they match, then `Reproduced`. It exits 1 if anything differs, and runs again the same way.
- **On Windows:** clone into a folder whose path is under about 150 characters. Windows stops at 260, and the longest path in the repository and its virtual environment is about 105.

The tests, as CI runs them: `uv run pytest -m "not slow"`. The slow ones need the GPU models or the network.

[`docs/reproducing.md`](docs/reproducing.md) walks from raw data to the logged number, file by file.

## Reproduce the final report's results table

```bash
uv run python scripts/results_table.py
```

- **What it prints:** the report's Section 7 tables, then `Reproduced`.
  - **Card F2,** the model-selection table: the four stage-2 verifiers on gold dev-test, each with its mean and SD over seeds, the Storyboard B slice (n = 35), its cost and its status.
  - **Card F3,** the system table: B0, classical, B1 and PolicyLens against the rule, gold and silver dev-test apart.
  - **D-042's sensitivity split:** each row on the 20 gold dev-test charts labelers read before the row freeze, on the 20 they didn't, and on those its own owner read.
- **How:** it replays the verdicts logged in `evals/results/2026-11-23-f2-dev-test/pairs.jsonl`, as the command above replays recorded model outputs. It recomputes every metric, spread, McNemar test and the rule, and it exits 1 if any differs from the logged run (D-067).
- **What it needs:** the same as above. It takes a few seconds, with no GPU, no API key and no network, and the same cases and labels the baseline runs on.

## The baseline and the metric

All three systems run on the same cases, labels, frozen tree and metrics, from the committed files. `reproduce.py --log` writes this table from the logged runs, and a test holds it to them:

<!-- BEGIN BASELINES -->
| System | Labels | Coverage | Decision accuracy | Evidence recall | Support precision | Logged run |
|---|---|---|---|---|---|---|
| **B0**, keyword rules, no model | silver | 10/40 | 35/40 | 0.850 (363/427) | n/a (no stage 2) | `evals/results/2026-11-19-b0-validation-silver-d059` |
| **B1**, BM25 and one LLM call | silver | 6/40 | 12/40 | 0.311 (133/427) | n/a (no stage 2) | `evals/results/2026-11-19-b1-validation-silver-d059` |
| **PolicyLens** | silver | 1/40 | 12/40 | 0.541 (231/427) | 0.882 (246/279) | `evals/results/2026-11-19-pipeline-validation-silver-d059` |
| **B0**, keyword rules, no model | gold | 7/40 | 30/40 | 0.769 (390/507) | n/a (no stage 2) | `evals/results/2026-11-21-b0-validation-gold-r2b` |
| **B1**, BM25 and one LLM call | gold | 6/40 | 14/40 | 0.308 (156/507) | n/a (no stage 2) | `evals/results/2026-11-21-b1-validation-gold-r2b` |
| **PolicyLens** | gold | 0/40 | 13/40 | 0.450 (228/507) | 0.892 (222/249) | `evals/results/2026-11-21-pipeline-validation-gold-r2b` |
<!-- END BASELINES -->

Every proportion in the run's `metrics.json` carries its Wilson 95% interval. How to read these numbers:
- **Validation is the tuning set, and B0's author saw its answers.** B0's rules were revised on validation. While tuning them, Track C's session read validation's concept manifests, which hold the planned statuses silver labels are written from (D-033). So B0's numbers here are tuning numbers, and optimistic. That, and chart lines that code writes in a few fixed phrasings (D-034), is why plain keyword rules score above the pipeline on these cases ([`docs/leakage.md`](docs/leakage.md)).
- **PolicyLens approves almost nothing yet.** Stage 2 was advisory while its off-the-shelf verifier disagreed with gold on 43% of spans (C9.3, D-047). Since Nov 17 it gates with the fine-tuned verifier, which disagrees on 7.9% (D-056).
  - On validation, one silver case approves, correctly, and no gold case does.
  - The limit is now extraction: the samples disagree on documentation criteria (F-010).
  - **Since Dec 4 nothing auto-approves.** On dev-test no candidate met card F3's rule, so stage 2 is advisory (D-064). These logged runs gate, as they ran. Advisory changes only their approvals, into escalations.
- **The labels:** silver labels come from the generator. Gold labels come from people, settled between the labelers (B7.2), and are reported apart. Each pool has its own 40 cases.
- **What the contract asks** (Appendix A §4, with Amendment 4): the headline is escalation quality and citation accuracy.
  - **Escalation precision** (at least 0.70): of the cases sent to a nurse, how many the labels show with a criterion unmet, needing judgment or in conflict.
  - **Evidence recall** (at least 0.85): did it cite the chart sentence a label cites.
  - **Span validity** (1.00): is every surviving quote word for word in the chart.
  - **Support precision** (at least 0.95): of the citations passed as supporting, how many really are.
  - **Coverage and the false-approval rate** are still reported. With auto-approval off, the 5% false-approval target is reported as not certified, never as met.

[`evals/results/README.md`](evals/results/README.md) says which runs are current.

## How it works

```
LCD L34220 ─▶ Criteria tree                  offline, once per policy version; every node human-verified
                    │  queries · claims · tree
Patient chart ─▶ ① Retrieval ─▶ ② Span extraction ─▶ ③ Stage 1 ─▶ ④ Stage 2 ─▶ ⑤ Aggregation
(FHIR + notes)   BM25 + BGE-M3,  LLM quotes span      quote exists   quote supports   AND/OR tree,
                 fused, reranked  + stance            verbatim, in   the criterion?   structural
                                                      this chart?                     confidence
                                                                                          │
                                        AUTO_APPROVE · ESCALATE · INSUFFICIENT_DOCUMENTATION
```

- **Stage 1** is deterministic. A quote must match the source text at its character offsets, in this patient's chart, or it is rejected.
- **Stage 2** is an independent support check by an NLI model. A real quote that doesn't support the criterion is still a bad citation.
- **Confidence is structural.** It comes from criterion types, agreement between retrieval passes, self-consistency and verifier scores, never from a model's self-report.

## Data

- **Synthetic patients only:** no real patient data and no PHI.
  - The records come from [Synthea](https://github.com/synthetichealth/synthea) v4.0.0 (Apache-2.0), with fixed seeds.
  - The clinical notes are generated, with deliberate difficulties planted: negation, vague durations, contradictions, near-misses.
- **Public policy text only:** Medicare's *Lumbar MRI* local coverage determination, LCD L34220 v40, from the CMS Medicare Coverage Database ([D-014](docs/decisions/D-014-policy-source-medicare-lcd.md)).
  - The page isn't committed: CMS publishes it under the AMA's CPT license terms. The repository quotes the policy only as cited clauses, verbatim with their offsets: in the criteria tree, its drafts and the rubric.
  - The commercial guidelines we checked forbid use by AI systems without permission, so none of them is ever fed to a model.
- **The data version:** [`data/data_version.json`](data/data_version.json) records every committed data file's SHA-256, source and date, plus the policy pin, the Synthea seeds and every model pin. CI checks it. A committed file you change or delete comes back with `git checkout -- data`, and the check confirms it. Git-ignored files, such as raw Synthea output, don't come back that way. The frozen holdout files are committed since the freeze (D-031), and nobody opens them outside the scheduled reads.
- **The split** is seeded and patient-level, made at generation: `data/splits/assignment.v1.json`, by `assign` in `policylens/data/splits.py`. The holdout is opened twice, by a person, at pre-registered reads.

## Models

| Role | Model | Where it runs |
|---|---|---|
| Synthetic clinical notes | Google Gemma 4 31B | OpenRouter, paid, capped per run (D-023) |
| Evidence span extraction | NVIDIA Nemotron 3.5 Lightning (Amendment 3, D-058) | OpenRouter, free tier |
| Stage-2 LLM judge, for comparison | Thinking Machines Inkling Small | OpenRouter, paid, capped (D-041) |
| Embeddings, reranking | BAAI bge-m3 (MIT), bge-reranker-v2-m3 (Apache-2.0) | local GPU |
| Stage-2 verifier | DeBERTa-v3-base (MIT), fine-tuned on silver train: verifier v1 (D-056) | local GPU |

- **Pins:** every local model is pinned to an exact revision (`policylens/local_models.py`), and every API model by its ID (`policylens/llm/models.py`).
- **Families:** each LLM comes from a different family, so the model that writes the notes never also reads them.

## Repository

| Path | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | scope, contracts (§7), decisions (§8), the week plan with task IDs (§12), who does what (§13) |
| [`MODEL_CARD.md`](MODEL_CARD.md), [`RELEASE_PLAN.md`](RELEASE_PLAN.md), [`MONITORING.md`](MONITORING.md), [`THREAT_MODEL.md`](THREAT_MODEL.md) | the final model card, release plan, monitoring and threat model |
| [`docs/`](docs/README.md) | the docs map: specs, decision records, the datasheet, the labeling guide, the contract |
| `policylens/` | the package: `ingest/` and `criteria/` (policy), `data/` and `fhir/` (synthetic cases), `labels/` (gold and silver), `retrieval/`, `extract/`, `verify/`, `decide/` and `pipeline.py` (the system), `baselines/` (B0, B1), `eval/` (runner, metrics, CI gate, replay, holdout read), `api/` (the service, the review report, the PAS mapping) |
| `data/` | cases, labels, the criteria tree, the split, the policy pin, the data version |
| `evals/` | logged runs (`results/`), the recorded model outputs for replay (`suites/`), pre-registrations |
| `scripts/` | `reproduce.py` (the one command), `results_table.py` (the final report's tables), `run_eval.py` (any system on any dev cases), `fast_gate.py` (the CI gate), `data_version.py`, `holdout_read.py`. The `*_smoke.py` scripts check the models and endpoints on the Track C machine (C5.5) |
| `tests/` | the test suite; `-m "not slow"` is what CI runs |
| `web/` | the review report's template and style, and its A8.2 wireframe |
| `infra/` | the review service's image and its Azure deployment ([`docs/specs/deploy.md`](docs/specs/deploy.md)) |
| `.claude/`, [`CLAUDE.md`](CLAUDE.md) | the repository's guards, including the hooks that keep automated tools out of the holdout, and the rules for AI-assisted work here |

## Development setup

- **The policy page,** to rebuild the criteria trees: `uv run python -m policylens.ingest.lcd` downloads it from CMS. In a fresh clone it restores the git-ignored page if its policy text still hashes to the pinned one, and changes nothing in git (D-052). The command above doesn't need it.
- **Live LLM calls:** `cp .env.example .env` and add your own `OPENROUTER_API_KEY`. `.env` is git-ignored. Paid calls are capped per process (`POLICYLENS_MAX_SPEND_USD`, default $0.50, D-023) and must set `max_tokens`.
- **The Track C machine** (GPU):
  - `uv sync --extra track-c` installs CUDA 12.8 torch. A plain `uv sync` removes it.
  - `uv run python scripts/fetch_models.py` downloads the four pinned local models (5.85 GB).
  - `uv run pytest -m slow` runs the GPU tests.
- **Paths and text:**
  - The repo path may contain spaces, so quote paths in scripts.
  - Line endings are LF everywhere (`.gitattributes`); character offsets depend on it.
  - The Hugging Face cache lives in `.cache/hf`, set by `policylens/config.py`.

## Team

| Track | Scope |
|---|---|
| A | Policy, criteria and serving |
| B | Data and ground truth |
| C | Models, verification and evaluation |

## Contributing

- **One task per branch,** named `<track>/<TaskID>-<slug>`. Task IDs are in PLAN.md §12.
- **Pull requests:** someone from a different track reviews each one, and it states its metric impact. A change that changes data rewrites `data/data_version.json` in the same change (`scripts/data_version.py write`).
- **Frozen decisions:** PLAN.md §8 is frozen. New decisions get a record in `docs/decisions/`.
- **The holdouts** are opened only at the two scheduled reads.

## License

[MIT](LICENSE), for the code and for the data the repository holds. About the data:
- **It is synthetic.** The patients come from Synthea (Apache-2.0), and no real person is in any record. The clinical notes were generated with Google's Gemma 4 31B (D-023), an open model released under Apache 2.0. The labels were written by the team and by rule.
- **It is a stress mix,** built to test the system's hard cases. It isn't a sample of real charts, so its rates say nothing about real prior-authorization requests ([`docs/datasheet.md`](docs/datasheet.md)).
- **The policy page isn't included.** LCD L34220 is public CMS text. The criteria tree, its drafts and the rubric quote its clauses word for word, each with its character offsets, but the page itself isn't committed (D-014). The repository holds no commercial guideline and no ACR text.
- **The holdout is no longer a clean test.** Its cases and labels are released here, after their two pre-registered reads (the last on Dec 4, 2026), so a future system can't be tested on them unseen. A new system needs a new, unread test set.
