# PolicyLens

**Reading payer policy against the patient chart, and showing its work.**

PolicyLens is a decision-support system for prior authorization of lumbar spine MRI. It takes a coverage policy and a patient record, checks each policy criterion against the chart, and cites the exact chart sentence behind every conclusion. Every citation is verified twice: first that the quote exists verbatim, then that it actually supports the criterion.

It returns one of three outcomes: `AUTO_APPROVE`, `ESCALATE` to a human reviewer, or `INSUFFICIENT_DOCUMENTATION`, with a list of what is missing. **It never denies.** Only a human can, and only on an escalated case.

CS6170 AI Capstone · Northeastern University · Fall 2026

> **Status:** Week 1, planning. No code yet. [`PLAN.md`](PLAN.md) is the source of truth for scope, schemas, and milestones.

## How it works (planned)

```
Coverage policy ──► Criteria tree           offline, once per policy version; every node human-verified
                        │
Patient chart ──► Retrieval ──► Span extraction ──► Stage 1 ──► Stage 2 ──► Aggregator
 (FHIR + notes)  BM25 + dense,  LLM quotes the     quote exists  quote supports  AND/OR tree,
                 reranked       evidence span      verbatim?     the criterion?  structural confidence
                                                                                     │
                                         AUTO_APPROVE · ESCALATE · INSUFFICIENT_DOCUMENTATION
```

- **Stage 1** is deterministic. A quote must match the source text at its character offsets, or it is rejected.
- **Stage 2** is a separate support check run by an NLI model or an LLM judge. A real quote that does not support the criterion is still a bad citation.
- **Confidence is structural**: it comes from criterion types, agreement between retrieval passes, self-consistency, and verifier scores, never from a model's self-report.

## Data

- **Synthetic patients only**: [Synthea](https://github.com/synthetichealth/synthea) FHIR records plus generated clinical notes with deliberate difficulty injection. There is no real patient data and no PHI.
- **Public policy text only.** The proposed source is Medicare's *Lumbar MRI* coverage policy, LCD L34220 ([D-014](docs/decisions/D-014-policy-source-medicare-lcd.md)). The commercial guidelines we checked forbid use by AI systems without permission, so none of them is run through any model.

## Evaluation

The deliverable is the evaluation, not a demo:

- **Coverage at a false-approval ceiling**: the share of cases auto-approved while the false-approval rate stays under a fixed limit.
- **Criterion-level evidence recall**: whether the system found the right chart sentence for each criterion.
- **Support precision**: of the citations passed as supporting, the share that really do support the criterion.

Every rate carries a Wilson 95% confidence interval. Gold (hand-labeled) and silver (generator-labeled) results are reported separately. The holdout sets are frozen and opened twice.

## Team

| Track | Scope | Owner |
|---|---|---|
| A | Policy, criteria & serving | *TBD* |
| B | Data & ground truth | *TBD* |
| C | Models, verification & evaluation | Ishan Biswas |

Devadarshini Pazhanivel Thenmozhi · Ishan Biswas · Sri Sai Teja Mettu Srinivas

## Repository

| Path | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | Scope, schemas, architecture, milestones, frozen decisions (§8) |
| [`docs/decisions/`](docs/decisions/) | Architecture decision records, one file per decision |
| [`docs/criterion-taxonomy.md`](docs/criterion-taxonomy.md) | The four criterion types and how each is routed |
| [`docs/failure-taxonomy.md`](docs/failure-taxonomy.md) | Living log of failure modes, updated weekly |
| [`CLAUDE.md`](CLAUDE.md) | Context for Claude Code sessions in this repo |

The full code layout (PLAN.md §4) is added as each component is built.

## Working agreements

- PLAN.md §8 decisions are frozen; anything new gets an ADR in `docs/decisions/`.
- Every pull request is reviewed by someone from a different track and states its metric impact.
- Nobody merges their own evaluation metric.
- Holdout files are opened only at the two scheduled reads.

## License

To be decided by the team.
