# CLAUDE.md

PolicyLens: auditable prior-authorization decision support for lumbar spine MRI (CS6170 AI Capstone, Fall 2026).
[`PLAN.md`](PLAN.md) is the source of truth. If it is wrong, fix it first, then the code. [`CONTEXT.md`](CONTEXT.md), where present, explains the history.

## Hard rules

- **No denial outcome, anywhere.** Outcomes are `AUTO_APPROVE`, `ESCALATE`, `INSUFFICIENT_DOCUMENTATION` only (D-001).
- **`NOT_MET` ≠ `NOT_DOCUMENTED`.** Never collapse them (D-002).
- **Confidence is structural.** Never ask a model how confident it is (D-005).
- **Criterion-level labels only**, never case-level (D-007).
- **Never read or write `data/gold/holdout.jsonl` or `data/gold/silver_holdout.jsonl`.** They are opened twice, by people, at the scheduled reads (D-008).
- **Quotes are verbatim, with character offsets** into LF-normalized text. Track offsets through every transform (D-004).
- **Generator and pipeline use different model families** (D-010).
- **Never run commercial guideline text (Carelon, UHC/eviCore, Aetna, Cigna, NICE) through an LLM.** Their terms forbid it. Use the public Medicare policy (D-014).
- PLAN.md §8 decisions are frozen. Flag anything outside §3 scope instead of building it.

## How to work here

- Propose a plan and wait for an OK before writing code.
- Record non-obvious choices as ADRs in `docs/decisions/` (template inside).
- Every PR states its metric impact and is reviewed by another track.

## Environment

- Python 3.12, managed with `uv`.
- The Hugging Face cache lives in-project: `HF_HOME=.cache/hf`, git-ignored.
- The repo path contains spaces (`Python Sem 4`, `AI Capstone`). Quote every path in scripts and hooks.
- Line endings are LF, enforced by `.gitattributes`. Don't fight it: offsets depend on it.
- Heavy compute (embeddings, reranking, verifier fine-tuning, full eval runs) runs on the Track C machine. CI runs only a fast subset on cached outputs.
