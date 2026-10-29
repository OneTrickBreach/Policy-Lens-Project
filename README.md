# PolicyLens

**Reading payer policy against the patient chart, and showing its work.**

PolicyLens is a decision-support system for prior authorization of lumbar spine MRI. It turns a public Medicare coverage policy into a tree of checkable criteria. For each criterion, it cites the exact sentence in the patient's chart that decides it.

Every citation is verified twice: first that the quote exists word for word, then that it actually supports the criterion.

The system returns one of three outcomes:
- `AUTO_APPROVE`
- `ESCALATE`, to a human reviewer
- `INSUFFICIENT_DOCUMENTATION`, with a list of what's missing

**It never denies.** Only a human can, and only on an escalated case.

CS6170 AI Capstone · Northeastern University · Fall 2026

> **Status (Oct 12, 2026):** Week 5. Planning is complete and the proposal is submitted Oct 13; no code yet. [`PLAN.md`](PLAN.md) has the full week-by-week plan, contracts, and who does what.

## How it works (planned)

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
- **Stage 2** is an independent support check, run by an NLI model or an LLM judge. A real quote that doesn't support the criterion is still a bad citation.
- **Confidence is structural.** It comes from criterion types, agreement between retrieval passes, self-consistency, and verifier scores, never from a model's self-report.

## Models

| Role | Model | Where it runs |
|---|---|---|
| Synthetic clinical notes | Google Gemma 4 31B | OpenRouter (free tier for now) |
| Evidence span extraction | NVIDIA Nemotron 3 Super | OpenRouter (free tier for now) |
| Stage-2 LLM judge (comparison) | Thinking Machines Inkling Small | OpenRouter (free tier for now) |
| Embeddings / reranking | BAAI bge-m3 / bge-reranker-v2-m3 | local GPU |
| Stage-2 verifier | DeBERTa-v3 NLI, plus a fine-tuned DeBERTa-v3-base | local GPU |

Each LLM comes from a different model family, so the model that writes the notes never also reads them. If the free tier holds us back, we move that role to a paid model ([D-017](docs/decisions/D-017-llm-roles-openrouter.md)).

## Data

- **Synthetic patients only.** [Synthea](https://github.com/synthetichealth/synthea) FHIR records plus generated clinical notes with deliberate difficulty injection (negation, vague durations, contradictions, near-misses). There is no real patient data and no PHI.
- **Public policy text only.** Medicare's *Lumbar MRI* local coverage determination, LCD L34220 ([D-014](docs/decisions/D-014-policy-source-medicare-lcd.md)). The commercial guidelines we checked forbid use by AI systems without permission, so none of them is ever fed to a model.

## Evaluation

The deliverable is the evaluation, not a demo. We measure:
- **Coverage at a false-approval ceiling:** the share of cases auto-approved while the false-approval rate's 95% upper bound stays at or below 5%.
- **Criterion-level evidence recall:** did the system find the right chart sentence for each criterion?
- **Support precision:** of the citations passed as supporting, how many really are?

Every rate carries a Wilson 95% confidence interval. Gold (hand-labeled) and silver (generator-labeled) results are reported separately. The holdout sets are frozen and opened twice.

## Team

| Track | Scope | Owner |
|---|---|---|
| A | Policy, criteria & serving | Sri Sai Teja Mettu Srinivas |
| B | Data & ground truth | Devadarshini Pazhanivel Thenmozhi |
| C | Models, verification & evaluation | Ishan Biswas |

## Deployment

The planned deployment is a containerized FastAPI service plus a static HTML review report on **Azure Container Apps**, serving precomputed results ([D-018](docs/decisions/D-018-deploy-azure-container-apps.md)).

## Repository

| Path | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | Everything: scope, contracts (§7), decisions (§8), the week-by-week plan with task IDs (§12), person-by-person duties (§13), branch workflow (§14) |
| [`docs/decisions/`](docs/decisions/) | Architecture decision records |
| [`docs/criterion-taxonomy.md`](docs/criterion-taxonomy.md) | The four criterion types and how each is routed |
| [`docs/failure-taxonomy.md`](docs/failure-taxonomy.md) | Living log of failure modes, updated weekly |
| [`CLAUDE.md`](CLAUDE.md) | Hard rules for Claude Code sessions in this repo |

The code layout (PLAN.md §6) is created task by task.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 (uv can install it for you).

```bash
uv sync                      # Track C machine: uv sync --extra track-c (CUDA 12.8 torch)
cp .env.example .env         # then add your own OPENROUTER_API_KEY; .env is git-ignored
uv run pytest
```

- The repo path may contain spaces, so quote paths in scripts.
- Line endings are LF everywhere (`.gitattributes`); character offsets depend on it.
- The Hugging Face cache lives in `.cache/hf`, set by `policylens/config.py`.
- Track C machine only: `uv run python scripts/fetch_models.py` downloads the four pinned local models (5.85 GB), and `uv run pytest -m slow` runs the GPU tests. On that machine, always pass `--extra track-c` to `uv sync`: a plain `uv sync` removes torch.
- Paid LLM calls are capped per process (`POLICYLENS_MAX_SPEND_USD`, default $0.50, D-023) and must set `max_tokens`. Check the account with `uv run python scripts/llm_spend.py`.

## Contributing (team)

- **One task per branch.** Name it `<track>/<TaskID>-<slug>`, e.g. `b/B6.3-note-generator`. Task IDs are in PLAN.md §12.
- **Pull requests:** every PR is reviewed by someone from a different track and states its metric impact. Nobody merges their own evaluation metric.
- **Frozen decisions:** PLAN.md §8 is frozen. New decisions get an ADR in `docs/decisions/`.
- **Holdouts:** holdout files are opened only at the two scheduled reads.

## License

To be chosen before the repository is made public (Week 14).
