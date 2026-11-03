# D-046: The CI eval gate runs the real pipeline code on recorded model outputs

- **Status:** Accepted (Nov 3). Track C built it as C9.2; it is open to review by Track A or B.
- **Date:** 2026-11-03
- **Decided by:** Track C

## Context
- **What PLAN asks (§11.2).** A fast subset of 20 fixed gold-dev cases, run in CI with committed cached LLM outputs, with no API key or GPU. It fails the build if span validity is below 1.00, or if evidence recall or support precision drops more than 0.03 absolute below main's last result. A cache miss fails with a message to refresh the cache on the Track C machine.
- **The pipeline calls four models, not one.** BGE-M3 embeds chunks and queries, bge-reranker-v2-m3 orders passages, the LLM extracts, and DeBERTa-v3-large judges each span. CI installs without the GPU extra, so the last three can't run there either.
- **Two things kept a replay from being exact:**
  - **Truncated answers weren't cached.** A replay re-sent them, so a case that had met one couldn't replay offline (the Nov 3 gold warm run failed that way).
  - **Dense scores are float32 dot products.** BLAS kernels differ in their last bits between machines, and validation has chunks whose float32 scores are one unit in the last place apart. A swapped pair changes the passages' order, so the prompt, so its cache key.
- **Round-1 gold isn't settled.** Nine of the suite's 20 cases have unadjudicated status disagreements, which `derive.resolve` rightly refuses.

## Decision
- **Record every model output, and replay them** (`policylens/eval/replay.py`, `evals/suites/fast/`):
  - **Embedder:** each text's vector. Chunk vectors come through the embedding cache, so the recording keeps those entries.
  - **Reranker:** each (query, passage) score.
  - **NLI model:** each (premise, hypothesis) probability triple.
  - **LLM:** each request's cache entry.
- **What the recording covers.** A recording is keyed by exactly what each model was given. So a change to a chunk, a query, a prompt or a premise can't be answered: CI fails with the refresh message instead of scoring old outputs as the new code's.
- **What it doesn't cover.** Code after the models (stage 1, the onset check, aggregation, the metrics) runs for real. Floats round-trip exactly through JSON.
- **The suite** (`evals/suites/fast.json`) is every other one of the 40 gold validation cases by case ID. Its labels come from `data/gold/dev.jsonl`, with D-033's annotator flagged. It is JSON, not PLAN's `fast.yaml`, because the base install has no YAML parser and adding one isn't worth a dependency.
- **The baseline is main's** (`evals/suites/fast/baseline.json`). CI fetches main and reads its copy, so a branch can't loosen its own bar. When gold labels change, as at the settle or a new round, the change that lands them rewrites the baseline with `fast_gate.py baseline`. That needs no GPU, and the diff shows what moved.
- **Truncated answers are cached as truncated** (`llm/client.py`). A hit raises `TruncatedError` again with the same partial text, so a rerun takes the first run's retry path, offline too. The same request can't come back longer: `max_tokens` and the seed are part of the key.
- **Dense scores are computed in float64 and rounded to 9 places** (`retrieval/dense.py`), so every machine ranks alike. The ranking is unchanged on all 80 validation cases: 0 of 800 (case, leaf) rankings moved.
- **Before the settle, one label per criterion by a fixed rule** (`gate.one_label_each`): the adjudicated label, else a blind annotator's, then by name. That gives the gate a fixed reference. A reported number never uses it, and after the settle it picks what `resolve` picks.
- **Recording** is `scripts/fast_gate.py record` on the Track C machine. It replays what it recorded and replaces the old recording only if the replay reproduces the live run exactly.

## Alternatives considered
- **Score committed decisions only:** it never runs the code, so it can't catch a regression. That is what the gate is for.
- **Record retrieval results, not vectors:** CI would then never run chunking, BM25 or fusion. A retrieval change would pass on stale hits.
- **Run the models on CPU in CI:** it downloads about 4 GB of weights per run, and the CPU float32 outputs differ from the GPU's bf16 ones, so the LLM cache would miss anyway.
- **Pick 20 cases with no truncation and no unsettled label:** it biases the suite toward easy cases, and the settle would change it.

## Consequences
- **Size:** 4.9 MB, 487 files: 77 LLM entries (one truncated), 408 embedding files and `models.json`.
- **The first baseline (round-1 gold, provisional):** span validity 1.000, evidence recall 0.490, support precision 0.776.
- **Any change to retrieval, prompts, premises or the tree** needs a new recording from Track C before CI passes. That is the intended cost: such a change is exactly what the gate must re-measure.
- **The full suite** (Mon/Thu, Track C machine) stays the reported number. The gate only catches regressions between runs.
