# Reproducing the baseline: from raw data to the logged number

The one command:

```bash
uv run python scripts/reproduce.py
```

From a fresh clone it needs no GPU, no API key and no network after `uv sync --locked`, and takes a few seconds. It checks the Python version, the data version and the split. Then it runs B0, B1 and the PolicyLens pipeline on the smoke subset, silver then gold. It compares each run with its logged run in `evals/results/`: the same input hashes, models, prompt versions, recording and lock file, every decision, and every number but the timing. It prints each system's headline numbers, the run it matched, and `Reproduced`. It exits 1 if anything differs. Run it twice: it writes to the git-ignored `.cache/reproduce/`, and gives the same numbers.

This page follows the path the number takes, file by file. The leakage risks along the way are in [`leakage.md`](leakage.md).

## 1. The environment

| What | Where | Checked |
|---|---|---|
| Python 3.12 | `.python-version`, `pyproject.toml` (`requires-python`) | `reproduce.py` refuses another minor version (`repro.python_matches`) |
| Every package, pinned | `uv.lock`, installed by `uv sync --locked` (CI pins uv 0.8.13) | each run records the lock file's SHA-256 |
| Seeds | `policylens/repro.py`: `seed_everything` seeds Python's, NumPy's and, where installed, PyTorch's generators at the start of every run; every random draw that can change a result also has its own seeded generator. The one global draw is the LLM client's retry jitter, which changes only the wait | the seed is in each run's `config.json` |
| Machine | `repro.environment()`: Python, OS, CPU, GPU when there is one | in each run's `config.json`; the Track C machine's GPU checks are in `evals/results/env/` |
| GPU models | not needed here. The Track C machine runs them live (`uv sync --extra track-c`, `scripts/fetch_models.py`); everyone else replays their recorded outputs | the recording's self-check (section 4) |

## 2. The data and its version

All data is synthetic. Committed text is never regenerated, because the notes came from an API model and gold offsets index that exact text (D-019).

| Step | Code | Writes |
|---|---|---|
| The policy | `ingest/lcd.py` fetches LCD L34220 v40 and pins its hash. `ingest/parse.py` (`parse_page`) turns it into text with offsets (A6.1) | `data/policies/manifest.json` (URL, version, SHA-256, the policy text's SHA-256, retrieval date). The page itself is git-ignored; `uv run python -m policylens.ingest.lcd` restores it in a fresh clone when its policy text hashes to the pin (D-052). The command above doesn't need it |
| The criteria | `criteria/extract.py` drafts, `criteria/tree.py` builds, and Track A signs off and freezes the tree (A7.1, D-032) | `data/criteria/criteria_tree.v1.json`, `red_flags.v1.json`, `frozen.json`, `rubric.v1.md` |
| Synthetic patients | `data/synthea/run.py` runs Synthea v4.0.0 with fixed seeds; `data/synthea/cohort.py` (`facts`) reads each patient back | raw output git-ignored, regenerated from the seeds |
| **The split** | `data/splits.py`, `assign`: seeded (20261030), patient-level, stratified, made at generation before anyone reads a case | `data/splits/assignment.v1.json` |
| Each case's chart | `fhir/render.py` (`render_case`) renders the FHIR records as text. `data/notes/generate.py` (`generate_case`) writes the notes with planted difficulties. `data/cases.py` (`build_case`) assembles the case | `data/cases/dev/<partition>.jsonl` |
| Silver labels | `labels/silver.py` turns the generator's records into per-criterion labels | `data/gold/silver_dev.jsonl` |
| Gold labels | people, through `labels/batches.py` (sheets, seal, collect); every quote is checked by stage 1 on import | `data/gold/dev.jsonl` |

**The data version** is `data/data_version.json`: every committed data file's SHA-256, size, source and date, plus the policy pin, the Synthea release and seeds, and every model pin. `scripts/data_version.py check` compares it with the files, in CI and inside `reproduce.py`. A change that changes data rewrites it with `write`. If you delete `data/`, `git checkout -- data` brings back exactly these files, and the check confirms it.

**The holdout** was only hashes until its freeze (`data/splits/holdout_hashes.v1.json`, D-031). Since the freeze (Nov 7, B9.3), its files are committed with the freeze record, so they come back from git like the rest. Nobody opens them except the steward, twice, at the scheduled reads, through the logged loader ([`specs/holdout-read.md`](specs/holdout-read.md)). This command never reads them.

## 3. The smoke subset

Two suites, on the same committed cases file, `data/cases/dev/validation.jsonl`:
- `evals/suites/reproduce.json`: validation's silver pool, its 40 silver-labeled cases, scored on `data/gold/silver_dev.jsonl`;
- `evals/suites/reproduce_gold.json`: validation's gold pool, its 40 gold-labeled cases, scored on the settled gold labels in `data/gold/dev.jsonl` (WC12). Where a criterion has no adjudicated label, a blind labeler's spans come before the unblinded one's (D-033), as in the CI gate.

The cases are taken from the committed files as they are: the runner's pool selection keeps that pool's cases, and keeps the label file to them. `reproduce.py` checks every case against the split: it must be in `assignment.v1.json` as validation, with its pool, or as one of validation's own spares. A rejected case's slot goes to the same partition's next spare: 3 of validation's 80.

## 4. The systems

All three read the same cases, the same frozen tree and the same red flags, and return a schema-valid `Decision` for each case. Its outcome is one of `AUTO_APPROVE`, `ESCALATE` or `INSUFFICIENT_DOCUMENTATION`; nothing is ever denied.

| System | Code | What it does |
|---|---|---|
| **B0**, keyword rules | `baselines/b0_keywords.py`, `decide_case`, with `baselines/rules/b0_rules.v2.json` | regular expressions per criterion, no model. The floor any learned system must beat |
| **B1**, one LLM call | `baselines/b1_naive.py`, `decide_case` | BM25 retrieval, one extraction call covering every criterion, stage 1, a direct decision |
| **PolicyLens** | `pipeline.py`, `Pipeline.decide_case` | hybrid retrieval (`retrieval/hybrid.py`: BM25 and BGE-M3, fused, reranked); three extraction samples (`extract/spans.py`, `extract_samples`); stage 1, the quote verbatim at its offsets (`verify/span.py`); stage 2, support (`verify/support.py`, advisory per D-047); the tree's rules (`decide/aggregate.py`) |

**Replayed, not re-asked.** B1 and the pipeline call an API model and the GPU models. `evals/suites/repro/` (silver) and `evals/suites/repro-gold/` (gold) hold every output they produced on the smoke subset, recorded on the Track C machine (`reproduce.py record`), and the replay serves them back (`eval/replay.py`, D-046). If the code asks anything new, the replay refuses instead of guessing. The recording replaced the old one only after its own replay gave the live run's decisions and numbers exactly. A replayed run says so in its `config.json` (`replay`: the recording and its digest), and its `cost_and_latency` is the replay's timing.

## 5. The metric

`eval/runner.py`, `score`, per label pool:
1. **Gold outcomes are derived** from the criterion labels and the tree (`eval/derive.py`, `derive_outcomes`). Nobody labels a case's outcome (D-007).
2. **The metrics** are in `eval/metrics.py`, one function each (PLAN.md §11.1):
   - coverage (the share auto-approved) and the false-approval rate;
   - decision accuracy per outcome;
   - evidence recall (did it cite the chart sentence a label cites);
   - span validity;
   - support precision;
   - refuting-citation precision;
   - escalation precision;
   - red-flag false holds.
3. **Every proportion carries its Wilson 95% interval** (`eval/wilson.py`). z is a constant, so every machine computes the same bytes.

**Why these:** the contract's targets are coverage at a false-approval ceiling, evidence recall and support precision. B0 is scored on exactly the cases, labels and metrics the pipeline is.

## 6. The results log

`runner.run` writes `evals/results/<date>-<name>/`:
- `config.json`: the commit and whether the tree was clean, each input file's SHA-256, the tree's hash, the models and prompt versions, the pools, the seed and the environment;
- `metrics.json`: the numbers;
- `decisions.jsonl`: one decision per case;
- `trace.jsonl`: per case, what the extraction did.

`reproduce.py` compares a new run with the logged one: the input hashes, models, prompt versions, pools, recording and `uv.lock`, every decision (but its timestamp and commit), and every number but the timing. `--log` writes the README's baseline table and the results index from the logged runs, and a test holds both to them. Which runs are current is in [`../evals/results/README.md`](../evals/results/README.md).

## On the Track C machine

```bash
uv sync --extra track-c                        # the GPU packages
uv run python scripts/fetch_models.py          # the four pinned local models
uv run python scripts/reproduce.py record --suite gold   # B1 and the pipeline live, then the replay must match
uv run python scripts/reproduce.py --log --suite gold    # log the three runs and point the suite at them
```
