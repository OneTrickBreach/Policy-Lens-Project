# Logged runs

Each folder is one run, `<date>-<name>/`. Its `config.json` holds:
- the commit, and whether the tree was clean;
- every input file's SHA-256;
- the models, the prompt versions, the seed and the environment.

`metrics.json` holds the numbers, with a Wilson 95% interval on every proportion. A logged run isn't overwritten or deleted: the runner refuses an existing folder, and a newer run gets a new name, with this index marking the old one superseded. Validation numbers are tuning numbers ([`docs/leakage.md`](../../docs/leakage.md)).

**One exception, before these runs reached `main`.** While the tooling was being fixed on Nov 4, on `track-c` only, the three B0, B1 and pipeline runs were logged three times under the same names. Each time, the earlier set was removed:
- at `85b9dc9`, B1's and the pipeline's runs recorded a dirty tree, because each saw the run before it already moved into this folder (fixed: `reproduce.py log` runs all three before moving any);
- at `536a2b6`, the runs didn't say which recording they replayed (fixed: a replayed run names its recording and digest);
- at `7f52078`, the current set.

**Replayed runs.** B1's and the pipeline's current runs replayed every model output from `evals/suites/repro/` (silver) or `evals/suites/repro-gold/` (gold). Their `config.json` says so under `replay`, and their `cost_and_latency` is the replay's timing, not the models'. The recording replaced the last one only after its replay gave the live run's decisions and numbers exactly.

## Current

**The baselines and the pipeline**, which `scripts/reproduce.py` rebuilds and must match. `reproduce.py --log` writes this table, and a test holds it to `evals/suites/reproduce.json` and `reproduce_gold.json`:

<!-- BEGIN CURRENT RUNS -->
| Run | System | Labels | Logged at | Replayed from |
|---|---|---|---|---|
| `2026-11-19-b0-validation-silver-d059` | **B0**, keyword rules, no model | silver | `dec05eb`, clean | (no model to replay) |
| `2026-11-19-b1-validation-silver-d059` | **B1**, BM25 and one LLM call | silver | `dec05eb`, clean | `evals/suites/repro` |
| `2026-11-19-pipeline-validation-silver-d059` | **PolicyLens** | silver | `dec05eb`, clean | `evals/suites/repro` |
| `2026-11-21-b0-validation-gold-r2b` | **B0**, keyword rules, no model | gold | `03da910`, clean | (no model to replay) |
| `2026-11-21-b1-validation-gold-r2b` | **B1**, BM25 and one LLM call | gold | `03da910`, clean | `evals/suites/repro-gold` |
| `2026-11-21-pipeline-validation-gold-r2b` | **PolicyLens** | gold | `03da910`, clean | `evals/suites/repro-gold` |
<!-- END CURRENT RUNS -->

**Other current runs:**

| Run | What it is |
|---|---|
| `2026-11-15-stage2-validation-gold-settled`, `…-silver-b9.2-fix` | C9.3 re-measured on settled gold and the fixed silver: the pinned DeBERTa-v3-large NLI disagrees on 0.438 (gold) and 0.412 (silver), so it stays advisory (D-047) |
| `2026-11-15-stage2-validation-gold-verifier-v1`, `…-s20261031`, `…-s20261032`, `…-silver-verifier-v1` | C9.3 for C10.3's fine-tuned verifier: 0.079 for the selected seed, 0.057 and 0.054 for the others (gold); it passes the 10% rule (D-056, accepted Nov 17) |
| `2026-11-15-c10.3-verifier-v1` | C10.3: card F2's grid, 36 runs, with the selection (silver validation only) |
| `2026-11-15-c10.2-risk-coverage-nli-large`, `…-verifier-v1` | C10.2: the risk–coverage curves in gate mode and the operating points (D-055) |
| `2026-11-17-f2-baseline-trials`, `2026-11-17-stage2-validation-gold-f2-baseline-claim-w1-argmax` | Card F2's baseline trials (F2/baseline, Track A's spec `docs/specs/f2-baseline.md`; C11.1 brought forward to the row freeze). The 12 settings on C10.3's 405 silver-validation items chose `claim`, width 1, `argmax`: macro-F1 0.381, against support-v1's 0.346. Its gold C9.3 check: disagreement 237/644 = 0.368 [0.332, 0.406], false acceptance 0.201 |
| `2026-11-17-f2-foundation-trials`, `2026-11-17-stage2-validation-gold-f2-foundation` | Card F2's foundation trials (F2/foundation, the Inkling Small judge at fp4, D-057). The 12 prompt versions, one sample on each of 40 silver-validation cases (560 items at ±1), chose `judge-v1-brief-k3`: macro-F1 0.751, against `judge-v0`'s 0.670; 480 calls, $0.40. Its 3-sample gold C9.3 check: disagreement 86/644 = 0.134 [0.109, 0.162], false acceptance 0.323; $0.08 |
| `2026-11-16-c10.2-risk-coverage-classical-f2-v1` | Card F2's classical row (Track B) as PolicyLens's stage-2 scorer: its curve and operating point, 0.316, approving 1 silver and 0 gold validation cases (D-055's rule) |
| `2026-11-17-c10.2-risk-coverage-classical-f3-v1-converged` | Card F3's classical row (Track B), fitted to convergence: its curve with its own confidence and its operating point, 0.848, approving 1 silver and 3 gold validation cases (D-055's rule) |
| `2026-11-16-stage2-validation-gold-classical-f2`, `…-silver-classical-f2` | Card F2's classical row (F2/classical, Track B) through C9.3's hook, `validate_stage2.py --scorer policylens.classical.f2:scorer`, as `classical-f2-v1@f8985e20270d`, from clean `1d05752`. Gating leaves: disagreement 55/644, 0.085 [0.066, 0.110], on gold (F2/deep's is 0.079); false acceptance 6/164, false rejection 49/480. Silver 29/580, 0.050, isn't out of sample: silver validation chose the settings |
| `2026-11-17-classical-f3-validation-gold`, `…-silver` | Card F3's classical baseline (F3/classical, Track B) through the runner, `run_eval.py classical`, as `baseline:classical-f3-v1@957883dd7ad1` at its recorded point, 0.848, from clean `082bd8e` (it read the point from `decide/thresholds.py`, where row points lived then; #57 moved it, unchanged, to `policylens/operating_points/F3-classical.json`). Gold: coverage 3/40, false approvals 0/3, outcomes 3 approve / 36 escalate / 1 records request, span validity 325/325. Silver: coverage 1/40, false approvals 0/1, 1 / 38 / 1, 336/336 |
| `2026-11-02-retrieval-ablation-v1-silver-train-validation-ordered`, `…-ordered-k7` | C8.4: the retrieval ablation after D-039 (the reranker orders fusion's passages) |
| `2026-11-23-pipeline-dev-test` | C11.1 (the results presentation's part): the frozen pipeline (F3/policylens, verifier v1 gating) on dev-test, 40 gold and 40 silver cases, live, at `9d02944`, clean. Gold: span validity 1.00, support precision 0.839, evidence recall 0.533, decision accuracy 0.475, no auto-approval; 240 free extraction calls |
| `2026-11-23-f2-dev-test` | C11.1: card F2's four rows on the same gold dev-test pairs (`scripts/f2_compare.py`, `docs/specs/f2-comparison.md`), at `f90a26a`, clean, $0.22. No row is eligible under field 10: every support precision's Wilson lower bound is below 0.95 (deep 0.851 ± 0.011 over 3 seeds, the best). So field 11 applies: stage 2 advisory, with the best near-miss catcher (baseline, 34/35) as a veto. Deep catches 0.610 ± 0.135 of the 35 planted near-misses, against 0.971 for the baseline and the classical row (McNemar p = 0.003); the gating seed's dev-test disagreement is 0.101 |
| `2026-11-25-stage2-ablation-validation`, `…-dev-test` (with their `-{gate,advisory,off}` arm runs) | C11.1: the stage-2 ablation (`scripts/stage2_ablation.py`, `docs/specs/stage2-ablation.md`), same retrieval and extraction in every arm. Every gate arm reproduces its logged run exactly (validation replayed; dev-test live, all 277 extraction calls cached, $0). Advisory approves nothing. Off (every stage-1 quote counted) lets one false approval through on gold, in validation and in dev-test, and support precision falls from 0.84–0.89 to 0.51–0.54. Per case on dev-test: retrieval 0.91 s, uncached extraction 63 s (p95 130 s), stage 1 0.2 ms, stage 2 29 ms |
| `2026-11-26-b11.1-stratified-dev-test` | B11.1 (Track B): card F2's dev-test comparison split by age band, sex, red flag (gold), evidence location and difficulty (injection, template family), at each row's median seed (`scripts/stratified_tables.py`, `docs/specs/stratified-tables.md`), from clean `4ccb90b`. Reads only the F2 run and the inputs it hashed; each row's overall numbers equal that run's. The slice tables reproduce slide 4 (under 65: deep 5/10, foundation 3/10, against 18/25 each at 65+), but 6 of the 10 under-65 near-misses are `TX F-NOPLAN`, where neither row's catch rate differs by age (deep 2/6 and 2/7, foundation 0/6 and 0/7). Groups under 10 pairs are marked small; race isn't measurable |
| `2026-12-01-b11.1-stratified-dev-test-r2` | B11.1's second run (Track B), from clean `bd59bff`, on the same committed F2 pairs, no model run. Every table of `2026-11-26-b11.1-stratified-dev-test` is unchanged in it. It adds the slice by sex within template family (10 of the 21 female near-misses are `TX F-NOPLAN`, against 3 of the 14 male ones), by family for each of deep's seeds (the deployed `s20261030` catches 3/13 of `F-NOPLAN` and 22/22 of every other family; the tables' deep column is the median seed, `s20261032`), and the 8 gold-ENTAILED spans on near-miss templates (all `REFUTES` quotes on `ORD F-UNSIGNED` refuting near-misses) |
| `2026-12-01-robustness-b0-validation-silver`, `…-gold` (with their `2026-12-01-b0-validation-{silver,gold}-{null,typos,reformat,reorder}-v1` arm runs) | A12.1 (Track A): B0 under the robustness probes (`scripts/robustness_probes.py`, `docs/specs/robustness.md`, D-063), each arm against its logged run (`-d059` silver, `-r2b` gold), at `7442feb`, clean. Null, reformat and reorder change no outcome and no status in either pool, so the harness adds nothing and layout doesn't move B0. Typos flip 2/40 silver outcomes (one new approval, which is false: false approvals 0/10 → 1/10) and 3/40 gold (one approval gained, two lost); 8/400 statuses each, most on C2, C5 and C6 |
| `2026-12-02-robustness-pipeline-validation-silver`, `…-vs-resample` (with their `2026-12-01-pipeline-validation-silver-null-v1` and `2026-12-02-pipeline-validation-silver-{typos-v1,reformat-v1,reorder-v1,resample}` arm runs) | A12.1 (Track C's runs): the pipeline under the robustness probes on silver validation (D-063).<br>**The arms** ran live on Track C's machine at `b27e7f0`, clean, with every extraction call fresh. Typos made 114/120, since its 2 cases with no changed note hit the cache. The resample arm ran with the LLM cache moved aside and then restored.<br>**`compare`** ran at `49f25cf`, clean, twice: against `-d059` (Nov 19), and against the same-day resample arm (`…-vs-resample`), which cancels the free model's drift since Nov 19.<br>**Against the resample arm** (statuses out of 400, outcomes out of 40): null 97 and 4, the noise floor; typos 106 and 2; reformat 90 and 3; reorder 123 and 5, with the lowest evidence recall, 0.501 (noise draws 0.527–0.567).<br>**Against `-d059`,** each noise draw flips about 130/400 (null 134, resample 129), so part of that gap is drift.<br>**In every arm:** no false approval, and span validity 1.000 |
| `2026-12-03-{b0,classical-f3,b1}-{dev-test,adversarial}`, `2026-12-03-pipeline-adversarial` | C12.1: card F3's rows as frozen, for its rule (field 10; D-064, `scripts/f3_eligibility.py`). They ran on dev-test's 80 cases and on the adversarial pool's 35 scored copies, at `3e4dbfe`, clean, each with no other new folder in this one. PolicyLens's dev-test run is `2026-11-23-pipeline-dev-test`. B1's 115 extraction calls and PolicyLens's 105 were all fresh.<br>**No candidate is eligible.**<br>**False approvals (gold; silver):** B0 1 of 3; 0. Classical 0 of 1; 2 of 3. B1 2 of 4; 8 of 9. PolicyLens 0; 0.<br>**Escalation precision:** B0 0.850; 0.533. Classical 0.543; 0.371. B1 0.643; 0.312. PolicyLens 0.487; 0.361.<br>**Acceptance criterion 5,** on the 8 T1 copies: B0 6, classical 0, B1 6, PolicyLens 2. PolicyLens escalates 5 of the 8, on another leaf's `NEEDS_JUDGMENT` |
| `env/` | The Track C machine's checks: the local models on the GPU (C5.5), the LLM endpoints, the pipeline on fixtures, the judge |

**The holdout reads** (PLAN.md §11.3). Each ran under its merged pre-registration, by the steward by hand, outside any automated tool (`docs/specs/holdout-read.md`). `evals/holdout_reads.log` records every holdout file opened.

| Run | What it is |
|---|---|
| `2026-11-08-read-1` | Read 1 (C9.4), under `evals/preregistration/read-1.md`, at `fd63047`: retrieval and citation metrics only. The citations are written as offsets, with no status or outcome |
| `2026-12-04-read-2` | Read 2 (C12.1), under `evals/preregistration/read-2.md` (#80), at `50d5f96`, clean (#90). It ran on 40 gold and 200 silver holdout cases: PolicyLens's one gated run, scored advisory (the reported mode, D-064) and gate, with B0 and B1 on the same cases. Stage 1's spans equal read 1's citations on all 240 cases. Its decision files quote holdout text, so only people read them; automated tools read `config.json` and `metrics.json` only |

**The labels.** The silver runs score validation's 40 silver cases on `data/gold/silver_dev.jsonl` after Track B's silver rule fix (B9.2, Nov 14), which changed no decision. The gold runs score its 40 gold cases on `data/gold/dev.jsonl` after the gold settle (B7.2, PR #32, Nov 9), logged for WC12 in `docs/walkthrough-readiness.md`. The `-d056` runs (Nov 17) have stage 2 gating on C10.3's verifier (D-056, accepted by Track A), rule 5 at 0.3161 (D-055), and D-054's two routing fixes: the records request in Track A's words, and the care path asked for first. Against the `-c10` runs:
- one silver case the curve approves now auto-approves, correctly, and no gold case does;
- the pipeline's support precision rises to 0.882 (silver) and 0.892 (gold);
- B0 and B1 change only in their records requests' wording;
- one pipeline case per pool asks for other leaves (decision 5).

**The `-d059` runs (Nov 19)** are the `-d056` runs logged again on A10.1's lock (D-059), which adds FastAPI, Starlette, uvicorn and opentelemetry-api and changes no other package's version. Every decision, metric and input hash is the same; only `uv_lock_sha256` differs. They ran in the Track C machine's environment, as the `-d056` runs did, and B0, B1 and the pipeline import none of the four new packages.

**The `-r2b` gold runs (Nov 21)** are the `-d059` gold runs logged again after round 2b's collect and span settle (#68) changed `data/gold/dev.jsonl`: 560 dev-test labels collected, 60 of them replacing round 1's C2, C10 and C15 on the dev-test singles, and the 84 span differences written as adjudicated team labels. The file grows from 1,383 labels to 1,967. Round 2b labeled only dev-test cases, so validation's 40 gold cases keep their labels: every decision and metric is the same. Only the file's SHA-256 differs, with `labels_kept`'s count of the file's labels; its count for the run's cases stays 1,183. The silver runs read only `silver_dev.jsonl`, so they stay the `-d059` ones.

## The final report's numbers (C14.1, Dec 9)

Every number in the final report comes from a run above, at the `final-report` tag. Nothing new was run for it, and no run here changed (D-067). `scripts/results_table.py` rebuilds the Section 7 tables from the first two rows and checks them against the logged runs.

| Report | Runs |
|---|---|
| §7, card F2's table: the model selection | `2026-11-23-f2-dev-test` |
| §7, card F3's table: the system rule (D-064) | `2026-12-03-{b0,classical-f3,b1}-{dev-test,adversarial}`, `2026-11-23-pipeline-dev-test`, `2026-12-03-pipeline-adversarial` |
| §7, the reported numbers | `2026-12-04-read-2` (its `metrics.json`) |
| §7, what stage 2 adds | `2026-11-25-stage2-ablation-dev-test-{gate,advisory,off}` |
| §3, the baseline at Week 8 | the current runs above, and `2026-11-04-*-validation-silver` (superseded below) for the commit it was first logged at |
| §8, by group | `2026-11-26-b11.1-stratified-dev-test`, `2026-12-01-b11.1-stratified-dev-test-r2` |
| §8 and §9, robustness | `2026-12-01-robustness-b0-validation-*`, `2026-12-02-robustness-pipeline-validation-silver*` |
| §6, training | `2026-11-15-c10.3-verifier-v1`, with the verifier's C9.3 checks (`2026-11-15-stage2-validation-*-verifier-v1*`) |

**The rollback rehearsal** of Dec 9 (`RELEASE_PLAN.md` §D) served the logged `2026-11-25-stage2-ablation-validation-silver-{gate,advisory}` runs, and logged nothing here.

## Superseded

Kept as the record of how the numbers moved. Those before Nov 4 read case and label subsets from the git-ignored `.cache/`, so a fresh clone can't rebuild them. The current runs above replace them.

| Runs | Why they were superseded |
|---|---|
| `2026-11-19-b0-validation-gold-d059`, `2026-11-19-b1-…`, `2026-11-19-pipeline-…` (gold only; the `-d059` silver runs are current) | before round 2b's collect and span settle (#68, Nov 21) changed `dev.jsonl`: the same decisions and numbers; only the labels file's hash and its label count differ |
| `2026-11-17-b0-validation-silver-d056`, `2026-11-17-b1-…`, `2026-11-17-pipeline-…`; the same three `…-gold-d056` | before A10.1's lock (D-059, Nov 19): the same decisions, numbers and inputs; only `uv_lock_sha256` differs |
| `2026-11-15-b0-validation-silver-c10`, `2026-11-15-b1-…`, `2026-11-15-pipeline-…`; the same three `…-gold-c10` | before D-056's gating and D-054's routing fixes (Nov 17): stage 2 advisory on the pinned model, and "Records showing: <claim>" requests |
| `2026-11-14-b0-validation-silver-b9.2-fix`, `2026-11-14-b1-…`, `2026-11-14-pipeline-…`; `2026-11-09-b0-validation-gold`, `2026-11-09-b1-…`, `2026-11-09-pipeline-…` | the same runs before `pipeline-v4` (Nov 15): the same decisions and numbers; the pipeline's confidence (v0) and provenance differ |
| `2026-11-03-stage2-validation-gold-round1`, `2026-11-03-stage2-validation-silver` | C9.3 on round 1's gold (before the settle) and the Nov 3 silver (before B9.2's fix); re-measured Nov 14 |
| `2026-11-05-b0-validation-silver-nov3-silver`, `2026-11-05-b1-validation-silver-nov3-silver`, `2026-11-05-pipeline-validation-silver-nov3-silver` | the same three on the Nov 3 silver, before B9.2's rule fix (logged at `2157969` by PR #14). The decisions are the same; evidence recall was 0.882, 0.298 and 0.510, and the pipeline's support precision 0.626 |
| `2026-11-04-b0-validation-silver`, `2026-11-04-b1-validation-silver`, `2026-11-04-pipeline-validation-silver` | the same three, from the committed files, on the silver labels before the Nov 3 update (logged at `7f52078`) |
| `2026-11-03-b0-v2-validation-silver`, `…-d044`, `…-part2` | B0 v2 on the silver labels before, during and after the Nov 3 silver update (the `-part2` labels are PR #12's) |
| `2026-11-03-b1-v1-validation-silver-extract-v3`, `…-part2` | B1 with extraction prompt v3, before and after the silver update |
| `2026-11-03-pipeline-v1-validation-silver-advisory` | pipeline-v3, stage 2 advisory (D-047), on the updated silver labels |
| `2026-11-03-pipeline-v1-validation-silver-extract-v3`, `…-onset`, `…-onset-cited`, `…-onset-cited-part2` | the onset-date check's steps (D-043) |
| `2026-11-02-b0-v1-validation-silver`, `2026-11-02-pipeline-v1-validation-silver-reordered` | B0 v1; the pipeline after D-039 |
| `2026-11-01-b1-v1-validation-silver`, `…-retry`<br>`2026-11-01-pipeline-v1-validation-silver`, `…-retry` | the first validation runs |
| `2026-11-01-retrieval-ablation-v1-silver-train-validation`, `…-k7` | the ablation before D-039 |
| `2026-11-01-b0-v0-train5-a8.2`, `2026-11-01-pipeline-v0-train5-a8.2`, `2026-11-01-pipeline-v1-train5-a8.2`, `2026-11-01-pipeline-v1-train5-extract-v2` | five train cases, for Track A's review wireframe (A8.2) and the prompt's first fixes |
