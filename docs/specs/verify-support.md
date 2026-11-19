# Stage 2: support verification (C8.3)

`policylens/verify/support.py` asks of every span that passed stage 1: does it really do what its stance says? (D-004)

```python
from policylens.verify.nli import DebertaNLI
from policylens.verify.support import verify_support

evidence = verify_support(evidence, tree, case, DebertaNLI())  # same order, with verdicts
```

- **Model.** DeBERTa-v3-large NLI (MNLI, FEVER, ANLI, LingNLI, WANLI), off the shelf: the pinned `nli_large` role, in bf16 on the GPU.
- **Pairs.** The premise is the span with its own sentence or line, so a fragment like "x6 weeks" can be read. It is capped at 400 characters around the span (about 100 tokens), cut at whitespace, and the span itself is always kept whole. Without the cap, a note in lowercase shorthand with no sentence breaks became the whole premise, and truncation cut the span out of what the model read. The hypothesis is the criterion's claim. Stage 2 never sees the retriever's or extractor's reasoning (D-009).
- **Verdict.** It is judged against the claim the stance implies (§7.3), so `ENTAILED` always means "the span does what its stance claims":

| Stance | NLI's top label | Verdict | `support_score` |
|---|---|---|---|
| SUPPORTS | entailment | `ENTAILED` | P(entailment) |
| SUPPORTS | contradiction | `CONTRADICTED` | P(entailment) |
| REFUTES | contradiction | `ENTAILED` | P(contradiction) |
| REFUTES | entailment | `CONTRADICTED` | P(contradiction) |
| either | neutral | `NOT_ENTAILED` | as above |

- **Decision rule.** Stage 2 takes the top label. The operating threshold on `support_score` is chosen on dev in C10.2, and validated against gold support labels before it gates approval (C9.3).
- **C9.3 (Nov 3): stage 2 is advisory (D-047).** On every gold validation span (round 1, provisional), stage 2 disagrees with the person's support label on 266 of 620 spans (0.43 [0.39, 0.47]); silver gives 0.56. That is past C9.3's 10% line, so its acceptance can't approve a case: the pipeline sends a case that would auto-approve to a nurse. `scripts/validate_stage2.py` re-measures any verifier the same way.
- **The onset-date check (`support-v1`, `verify/temporal.py`, D-043).** Code handles one case before the model sees anything:
  - **When:** the leaf is `TEMPORAL` (C2 in tree v1), and the span holds the episode's onset, every day of which is 0 to 27 days before the request date. Exactly four weeks is enough (rubric C2).
  - **What it concludes:** the claim is false. So `REFUTES` is `ENTAILED` with score 1.0, and `SUPPORTS` is `CONTRADICTED` with 0.0. The verifier is `onset-date-check@support-v1`, so the report shows a rule settled it, and those spans aren't sent to the model.
  - **What counts as the episode's onset** (only a date the quote gives as when the symptoms began, inside the cited text):
    - a rendered FHIR Condition naming low back pain, sciatica, lumbar or radicular pain, with the date on its `Onset:` line;
    - a sentence naming the episode or "symptoms", then "began"/"started" right after it, "onset", or "since", and then the date.
  - **What never counts:** visit, order, imaging, PT and medication-start dates (care shorter than four weeks is `NOT_DOCUMENTED`).
  - **Vague dates:** a month and year is read as its first day, so it settles only if the whole month would. Vaguer dates aren't read, and neither is a date after the request.
  - **What it leaves alone:** an onset four or more weeks back settles nothing on its own, so it goes to the model as usual.
  - **Where the citation comes from:** the extractor never cites an onset record, so the pipeline cites each recent one itself (`pipeline-v2`, `docs/specs/pipeline.md`). On the 40 silver validation cases the check then fires in exactly the 14 that silver refutes by onset.
- **Context width.** `premise_for(..., neighbors=n)` adds n whole sentences or lines on either side, capped at 400 characters per sentence of width (1,200 for n = 1). The pipeline uses 0. Card F2's runs (C11.1) run each row at its own width (D-057): deep and the classical row at 0 (the classical row uses deep's pairs, and its card grid has no width), the judge at `F2_NEIGHBORS` (1, the span's sentence plus one on either side), and the baseline at 1 (its trials' choice). `STAGE2_VERSION` stays `support-v1` under every width, template and mapping, so `validate_stage2.py` records all three in `config.stage2` on every run (Track A's review, Nov 17).
- **Spans that failed stage 1** stay `UNCHECKED`, with no score and no verifier.
- **`verifier`** records the model and revision, e.g. `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli@b3546ea6b034`.

## The fine-tuned verifier v1 (C10.3, D-056)

`DebertaNLI(checkpoint=...)` loads a C10.3 checkpoint, with the same pairs, verdict table and scores as above. Its name is the run plus its weights' hash, e.g. `policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a`.

- **Training** (`policylens/train/`, `scripts/train_verifier.py`):
  - DeBERTa-v3-base NLI (`nli_base`) on the fixed B9.2 silver, train partition, with BM25 hard negatives;
  - card F2's grid of 12 points × 3 seeds;
  - selection on silver validation only.
- **C9.3 on settled gold validation (Nov 14):**
  - disagreement 51/644 = 0.079 [0.061, 0.103], against the pinned model's 282/644 = 0.438;
  - false acceptance 16/164 = 0.098.
  - It passes C9.3's 10% rule; the pinned model, re-measured, doesn't.
- **Stage 2 gates with v1 since Nov 17** (D-056, accepted by Track A). `verify.nli.gating_nli` loads the selected checkpoint from `.cache/verifier/v1/` (git-ignored) and refuses any weights whose SHA-256 isn't the archived one. The weights are the private repository's Release `verifier-v1`, and `data/data_version.json` records their hash.

## Other rows' scorers (card F2's classical row, Nov 15)

Any object with a `name` and `probs(pairs)` is a stage-2 scorer (`NLIScorer`). Another row's loads by import path (`verify.nli.load_scorer`; `validate_stage2.py --scorer`, `run_eval.py pipeline --scorer`), wrapped in `CheckedScorer`. That wrapper refuses, on every call, anything but one row per pair of the three labels, each in [0, 1] and summing to 1. The scorer is named `classical…@<12 hex of its weights file's SHA-256>` (the file is required), so it can't pass for the pinned model or a C10.3 checkpoint, and its own operating point is keyed by that name. The scorer sees the (premise, claim) pairs only. The stance is applied after it by the verdict table (`support.judge`), so the scorer predicts plain NLI, as DeBERTa does. See `docs/specs/eval.md`, "Other rows' models".

## The Inkling Small judge (`judge.py`, D-041)

Card F2's foundation-model candidate. It's for comparison only: F2's runs (C11.1) call it, and the pipeline never does.

```python
from policylens.verify.judge import verify_support_judge

j = verify_support_judge(evidence, tree, case)  # j.evidence: as verify_support returns it
```

- **Model.** The paid `thinkingmachines/inkling-small`, on its one provider (DeepInfra; fp8 until Nov 17, then fp4, its only build, per D-057). Every call passes `allow_paid=True` and at most 2,000 output tokens, with a 1,000-token thinking budget. Routing caps the price at the list price, and the run stops at `POLICYLENS_MAX_SPEND_USD` (D-023).
- **Pairs.** They are DeBERTa's pairs: `premise_for` and the claim. Two citations of one span for one criterion are sent once.
- **The call.** All of a case's pairs go in one call, as numbered items. For each item the model says `ENTAILS`, `CONTRADICTS` or `NEITHER`, and answers in JSON. The prompt holds only these items and the instructions (`judge-v0`, zero-shot). No stance, rubric, policy wording or guideline text goes in it.
- **Verdict per sample.** The label maps through the table above, read as NLI's entailment, contradiction or neutral, so every candidate shares one mapping.
- **Three samples,** drawn as extraction draws them:
  - sample 0 at the model's default temperature, with no seed;
  - samples 1 and 2 at temperature 0.7, with seeds 1 and 2.
- **Score and verdict.**
  - `support_score` is the share of samples whose verdict is `ENTAILED` (D-005). With three samples it takes four values: 0, 1/3, 2/3 and 1.
  - The verdict is the one more than half the samples return. Otherwise, including a 1–1–1 split, it's `NOT_ENTAILED`.
- **Failures:**
  - An unreadable or cut-off answer is sent once more, with seed 1000 plus the sample's index. Any other failed call isn't retried.
  - A pair a sample skips, labels twice with different labels, or labels with an unknown word counts as `NEITHER` in that sample, and the sample's `problems` say so.
  - If every sample fails, the evidence stays `UNCHECKED`, and `failed` says why.
  - A cache miss offline and the spending cap stop the run.
- **Smoke run** (`scripts/judge_smoke.py`, `evals/results/env/2026-11-02-judge-smoke.json`): 3 silver validation cases with 3 samples each, on the pipeline's verified spans.
  - It made 9 calls, with no failures or retries, for $0.0036 in all.
  - The judge's verdict matched DeBERTa's on 22 of 34 spans.
  - It's a plumbing check: there are no gold labels in it.
- **F2's context:** card F2's judge runs pass `neighbors=F2_NEIGHBORS` to `verify_support_judge`; the other rows use their own widths (above, D-057). The smoke run used the pipeline's width, 0.

**Known weaknesses, from the C5.5 smoke pairs:**
- **Clinical inference.** The off-the-shelf model calls "progressive ankle weakness" → "progressive neurological deficit", and a positive straight-leg raise → "radiculopathy", neutral. That is the case for fine-tuning (C10.3).
- **Negated near-misses.** The model reads "started PT last week" against "completed at least four weeks" as neutral, not a contradiction. So a REFUTES citation of a near-miss comes out `NOT_ENTAILED`. The decision logic doesn't read that as silence: a verified span that stage 2 didn't accept makes the criterion `NEEDS_JUDGMENT`, and on a `MET` criterion it blocks approval (`docs/specs/pipeline.md`). So the case goes to a nurse; it isn't `NOT_MET`, and it isn't a records request. How often this happens on dev is a number to watch.

## Card F2's foundation trials (Nov 17, C11.1 brought forward to the row freeze)

`verify/judge.py` holds card F2's 12 prompt versions: four wordings (`base`, `careful`, `strict`, `brief`) × 0, 3 or 6 worked examples. The examples are drawn once from silver-train by `scripts/judge_examples.py` and committed in `judge_examples.v1.json`. `judge-v0` is the base wording with none.

- **The trials** (`scripts/f2_foundation_trials.py`, `evals/results/2026-11-17-f2-foundation-trials/`):
  - one sample per case on validation's 40 silver cases: C10.3's pairs at ±1, 560 items;
  - scored by `finetune.scores`, chosen by `finetune.select` (ties to fewer examples, then the earlier wording);
  - every version with examples beat every version without;
  - the choice is **`judge-v1-brief-k3`**, at macro-F1 0.751, against `judge-v0`'s 0.670;
  - 480 calls at fp4 (D-057), $0.40.
- **Its gold C9.3 check, three samples** (`…-stage2-validation-gold-f2-foundation/`): disagreement 86/644 = 0.134, false acceptance 53/164 = 0.323. That is a check, not an input. For comparison, C10.3's verifier scores 0.079 and 0.098, and the pinned model 0.438 and 0.140.
