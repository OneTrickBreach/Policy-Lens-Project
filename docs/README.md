# Docs map

## Start here

| Read | For |
|---|---|
| [`../README.md`](../README.md) | what PolicyLens is, setup, and the one command |
| [`reproducing.md`](reproducing.md) | the path from raw data to the logged number, file by file |
| [`leakage.md`](leakage.md) | where test information could reach tuning, and what stops it |
| [`../PLAN.md`](../PLAN.md) | everything else: scope, contracts (§7), decisions (§8), the week plan with task IDs (§12) |
| [`walkthrough-readiness.md`](walkthrough-readiness.md) | the Week 9 code walkthrough's checklist and who does what |

## What we agreed to deliver

- [`contract/`](contract/): the signed Development Contract and NDA. Its specification (`spec.tex`, Appendix A) fixes what is delivered and how it is accepted. Signed amendments are listed in [`contract/amendments.md`](contract/amendments.md).
- [`decisions/`](decisions/): one record per non-obvious decision (D-001 onward), indexed in its README.
- [`acceptance.md`](acceptance.md): the written statement, before the showcase, of the acceptance criterion not met (criterion 5) and why (E13.2).
- **The final report's records,** at the repository root: [`../MODEL_CARD.md`](../MODEL_CARD.md), [`../RELEASE_PLAN.md`](../RELEASE_PLAN.md), [`../MONITORING.md`](../MONITORING.md) and [`../THREAT_MODEL.md`](../THREAT_MODEL.md) (D-067).

## The data and its labels

| Doc | What |
|---|---|
| [`datasheet.md`](datasheet.md) | the synthetic data, and every disclosure about what people saw |
| [`governance-plan.md`](governance-plan.md) | the data's purpose, ruled-out uses, stewards, access and retention, as they stand at the final report |
| [`difficulty-taxonomy.md`](difficulty-taxonomy.md) | the planted difficulties (negation, vague durations, contradictions, near-misses) and silver's rules |
| [`labeling-guide.md`](labeling-guide.md) | how gold is labeled, and the per-criterion rubric (D-020) |
| [`labeling-paper-cases.md`](labeling-paper-cases.md) | the ten worked paper cases |
| [`criterion-taxonomy.md`](criterion-taxonomy.md) | the four criterion types and how each is routed |
| [`failure-taxonomy.md`](failure-taxonomy.md) | failure modes found so far, with their fixes |

## How each part works: `specs/`

| Area | Specs |
|---|---|
| Policy and criteria (Track A) | [`ingest`](specs/ingest.md), [`criteria`](specs/criteria.md), [`f1-rules`](specs/f1-rules.md), [`pas`](specs/pas.md), [`api`](specs/api.md), [`review-report`](specs/review-report.md), [`deploy`](specs/deploy.md), [`robustness`](specs/robustness.md), [`demo`](demo.md) |
| Data (Track B) | [`synthea-lbp-module`](specs/synthea-lbp-module.md), [`fhir-render`](specs/fhir-render.md), [`note-generator`](specs/note-generator.md), [`imaging-order`](specs/imaging-order.md), [`record-extras`](specs/record-extras.md), [`cases-splits`](specs/cases-splits.md), [`template-disjointness`](specs/template-disjointness.md), [`pt-missing-copies`](specs/pt-missing-copies.md), [`classical-features`](specs/classical-features.md), [`f2-classical`](specs/f2-classical.md), [`f1-classical`](specs/f1-classical.md), [`f3-classical`](specs/f3-classical.md), [`adversarial-subset`](specs/adversarial-subset.md) |
| Labels (Track B) | [`silver-labels`](specs/silver-labels.md), [`labels-sheets`](specs/labels-sheets.md), [`labels-batches`](specs/labels-batches.md), [`labels-agreement`](specs/labels-agreement.md), [`silver-audit`](specs/silver-audit.md), [`silver-gold-gap`](specs/silver-gold-gap.md), [`stratified-tables`](specs/stratified-tables.md), [`dev-test-exposure`](specs/dev-test-exposure.md) |
| The system (Track C) | [`schemas`](specs/schemas.md), [`llm`](specs/llm.md), [`local-models`](specs/local-models.md), [`retrieval`](specs/retrieval.md), [`verify-span`](specs/verify-span.md), [`verify-support`](specs/verify-support.md), [`pipeline`](specs/pipeline.md), [`baselines`](specs/baselines.md), [`f2-comparison`](specs/f2-comparison.md), [`stage2-ablation`](specs/stage2-ablation.md) |
| Evaluation (Track C) | [`eval`](specs/eval.md), [`eval-gate`](specs/eval-gate.md), [`holdout-read`](specs/holdout-read.md), [`error-analysis`](specs/error-analysis.md) |
| The repository's guards | [`hooks`](specs/hooks.md) |

## Course material

- [`storyboards/`](storyboards/): the Interaction Walkthrough (Oct 20).
- [`experiment-cards/`](experiment-cards/): the Architecture Seminar's cards F1 to F3 (Oct 29).
- [`status/`](status/): phase checkpoints, and the baseline gate's written status (C7.3).
