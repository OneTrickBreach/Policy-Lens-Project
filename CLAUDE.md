# CLAUDE.md

PolicyLens: auditable prior-authorization decision support for lumbar spine MRI (CS6170 AI Capstone, Fall 2026).
[`PLAN.md`](PLAN.md) is the source of truth. If it is wrong, fix it first (by PR), then the code.

## Hard rules

- **No denial outcome, anywhere.** Outcomes are `AUTO_APPROVE`, `ESCALATE`, `INSUFFICIENT_DOCUMENTATION` only (D-001).
- **`NOT_MET` ≠ `NOT_DOCUMENTED`.** Never collapse them (D-002).
- **Confidence is structural.** Never ask a model how confident it is (D-005).
- **Criterion-level labels only**, never case-level (D-007).
- **Never read or write `data/gold/holdout.jsonl`, `data/gold/silver_holdout.jsonl`, or anything under `data/cases/holdout/`.** They are opened twice, by people, at the scheduled reads (D-008).
- **Quotes are verbatim, with character offsets** into NFC, LF-normalized text. Track offsets through every transform (D-004, D-016).
- **Generator and pipeline use different model families** (D-010, D-017).
- **Never run commercial guideline text (Carelon, UHC/eviCore, Aetna, Cigna, NICE) through an LLM.** Their terms forbid it. Use the public Medicare policy (D-014). The ACR Appropriateness Criteria the labeling rubric cites are read by people only, too (D-020).
- **No personal information** in code, docs, commits, or PRs.
- PLAN.md §8 decisions are frozen. Flag anything outside §3 scope instead of building it.
- **The signed Development Contract's specification** (`docs/contract/`, Appendix A) fixes what we deliver and how it is accepted. Flag any task that would change it; that needs a signed amendment first.

## How to work here

- Every task has an ID in PLAN.md §12 and its own branch (`<track>/<TaskID>-<slug>`, PLAN.md §14).
- Read PLAN.md §7 (contracts) and the task's entry before planning. Propose a plan and wait for an OK before writing code.
- Stay inside the task's paths. If the task needs another track's files or a schema change, stop and flag it; contract changes go in their own `schema/` PR.
- Don't edit PLAN.md unless asked. Record non-obvious choices as ADRs in `docs/decisions/` (template inside).
- Every PR states its metric impact and is reviewed by another track.

## Environment

- Python 3.12, managed with `uv`.
- The Hugging Face cache lives in-project: `HF_HOME=.cache/hf`, git-ignored.
- The repo path contains spaces (`Python Sem 4`, `AI Capstone`). Quote every path in scripts and hooks.
- Line endings are LF, enforced by `.gitattributes`. Don't fight it: offsets depend on it.
- Heavy compute (embeddings, reranking, verifier fine-tuning, full eval runs) runs on the Track C machine. CI runs only a fast subset on cached outputs.
