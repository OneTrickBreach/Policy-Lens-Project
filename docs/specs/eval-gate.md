# The CI eval gate (C9.2)

PLAN.md §11.2 and D-046. The code is `policylens/eval/gate.py` and `policylens/eval/replay.py`; the script is `scripts/fast_gate.py`.

## What CI runs

On every push and PR, after the tests:

```bash
git fetch --depth=1 origin main
uv run python scripts/fast_gate.py check --baseline-ref FETCH_HEAD
```

- **The suite** is `evals/suites/fast.json`: 20 gold validation cases (every other one of the 40, by case ID), tree v1, and gold labels from `data/gold/dev.jsonl`, with D-033's annotator flagged.
- **The run** is the real pipeline, with every model output replayed from `evals/suites/fast/`. It needs no GPU, no weights and no API key.
- **It fails when:**
  - span validity is below 1.00;
  - evidence recall or support precision is more than 0.03 below main's `evals/suites/fast/baseline.json` (an equal drop of 0.03 passes);
  - the replay can't answer a call.

## When it fails

| Message | Why | What to do |
|---|---|---|
| `fell from … on main` | a metric dropped | fix the regression, or explain it in the PR |
| `the replay can't answer` | the change alters a chunk, query, prompt, premise or the tree, so no recording covers it | Track C records the suite again (below) |
| `the gold labels changed since main's baseline` | a labels change (a settle, a new round) | rewrite the baseline in the same change (below) |

## Recording (Track C machine)

```bash
uv run python scripts/fast_gate.py record
```

- It runs the live models on the suite, keeping every output, and writes a new baseline.
- It then replays what it recorded, and replaces `evals/suites/fast/` only if the replay reproduces the live run exactly.
- LLM calls are served from the local cache where possible, so only new requests are sent (free models).
- Commit the folder: about 5 MB.
- **Short paths (E9.3).** The recording keeps its entries at `embeddings/<8 hex>/<32 hex>.npy` and `llm/<32 hex>.json`, at most 75 characters (`replay.RecordedEmbeddingCache`, `RecordedDiskCache`). That way a Windows clone works in deep folders. The live caches under `.cache/` keep their layout. A test holds every committed path to 100 characters or less.
- **The reproduce suite** (`evals/suites/repro/`, for `scripts/reproduce.py`) is recorded the same way: `reproduce.py record`, then `reproduce.py --log`. It holds B1's and the pipeline's outputs on validation's silver pool, 9.5 MB.

## Rewriting the baseline (any machine)

```bash
uv run python scripts/fast_gate.py baseline
```

- It replays the recording and writes `baseline.json`.
- Use it when gold labels change, or after a change the reviewers accept that moves a metric. The diff shows what moved, so the reviewer sees the new bar.

## Before the gold settle

- Round-1 gold has unadjudicated status disagreements on 9 of the 20 suite cases.
- The gate takes one label per criterion by a fixed rule (`gate.one_label_each`): the adjudicated label, else a blind annotator's, then by name.
- That is a fixed reference for catching regressions, never a reported number. After the settle it picks what `derive.resolve` picks, and the baseline is rewritten.

## The first baseline (Nov 3, round-1 gold, pipeline-v3)

- Span validity 1.000.
- Evidence recall 0.490.
- Support precision 0.776.
