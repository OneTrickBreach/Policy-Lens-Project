# Holdout read 2: pre-registration

- **Status:** Merged Dec 4, all three approving: Track A (Dec 3, re-checked Dec 4), Track B (Dec 4), and Track C, which wrote it (#80). It is merged before the read (PLAN.md §11.3, step 1).
- **Evaluation steward:** Track C, who runs the read by hand, outside Claude Code (§11.3, step 2).
- **When:** PLAN.md and the specification set read 2 by Dec 1. It runs once this record merges. The system it reads is byte for byte the one that ran dev-test on Nov 23 (below), so the delay changes nothing it measures.

## What this record settles

1. **Card F3's result comes first** (field 10: "recorded in a decision record before holdout read #2"). D-064 applies the rule on dev-test. No candidate is eligible: B0, classical and B1 each approve a case wrongly, and every candidate's escalation precision is below 0.70 in at least one pool. Classical's row is a single run of one weights file (`f3_classical.v1.json`, seed 20261030), so it is still preliminary until its three seeds run (as `RELEASE_PLAN.md` §3 says of the classical row). So field 11's fallback applies: auto-approval is switched off, and every case is escalated or returned with a records request. The holdout never chooses between candidates (field 4).
2. **The reported mode is stage 2 advisory** (D-047), which is that fallback for PolicyLens: nothing auto-approves. The team agreed on it after the results presentation, and card F2 reaches the same mode (field 11: no row eligible, C11.1). The pipeline as frozen gates with verifier v1 (D-056). Its dev-test disagreement is 0.101, just over the specification's 10% line (Appendix A §2, F2).
3. **Gate is reported beside it,** from the same run: what the frozen gating would have approved. It is not a selected system, and no claim rests on it.
4. **B0 and B1 run in this read, as frozen,** on the same cases (specification §4: "scored per criterion against B0 and B1"; card F3, field 4). The holdout is opened only twice, so this is their one chance.
5. **The veto isn't run.** That departs from card F2's field 11 itself, not only from `RELEASE_PLAN.md`. Field 11 says: "The candidate with the highest near-miss catch rate runs as a veto. The nurse sees its verdict and score with a warning, "support check not validated: read the sentence", and no case auto-approves on its word."
   - `RELEASE_PLAN.md` names the NLI baseline as that veto. No code builds it, and it was never run on dev.
   - Under advisory nothing approves, so a veto can't change an approval. But under advisory stage 2 can still force an escalation, so a veto could turn a records request into an escalation, and move statuses. That would make it a new, unmeasured system, read first on the holdout.
   - So read 2 runs the frozen F3/policylens row as it ran on dev-test, and reports the veto as not built.
   - **This record is the written notice of the departure to the originator** (Contract Clause 4), as D-064 is for card F3's field 11.
6. **Read 1's extraction answers are reused.** The LLM cache key is the model, prompt version, criteria, document hashes, sample index, messages and parameters (`llm/cache.py`). For PolicyLens, every one of those is the same as at read 1. So the read clone's cache answers read 2's extraction requests with read 1's answers (Nov 7–8), as any rerun of a logged run does.
   - **Why:** read 1 and read 2 then differ only where the system changed after read 1 (stage 2's verifier, the decision rules, confidence and rule 5). The holdout's text goes to the free endpoint again only for requests that are new, which are B1's. And the read takes minutes for PolicyLens, not 13 hours.
   - **The cost:** read 2's extraction is the endpoint's draw from Nov 7–8, not December's. The free model's answers have moved since (A12.1, below).
   - **What it reports:** `metrics.json` counts the extraction calls cached and made, per system. If the read clone's cache doesn't hold read 1's answers, the calls are made fresh and the counts say so.
   - **A check on it** (Track A's review). Retrieval and stage 1 haven't changed since read 1: `retrieval/` and `extract/` have no diff from `fd63047` to `9d02944`. So if every PolicyLens call is cached, stage 1's spans should equal read 1's citations exactly: criterion, document, offsets, stance and `span_verified`. Only the support verdicts and scores should differ, since stage 2 changed. The report says whether they do.

## What read 2 measures

The full suite (PLAN.md §11.1, specification §4). It runs on both holdouts apart: the 40 gold holdout cases, on the steward's labels (D-048), and the 200 silver holdout cases, on the re-frozen silver (D-053). Gold and silver are never pooled.
- Every proportion carries its Wilson 95% interval. A target counts as met only if the whole interval clears it.
- Every number is reported, met or not (contract, "Honest reporting").

| Metric | Target (specification §4) | In read 2 |
|---|---|---|
| False-approval rate | Wilson upper bound ≤ 5% on the silver holdout; gold as a point estimate with its interval | **Advisory:** 0 of 0 approvals by construction. That is reported as such, never as a met target. **Gate:** the observed count and interval, beside the limit below (D-045) |
| Coverage (headline) | reported, with its interval | **Advisory:** 0 by construction. **Gate:** observed. Card F3's field 11 moves the headline to escalation quality and citation accuracy (D-064) |
| Evidence recall | ≥ 0.85 | One value for both modes: the citations are the same run's |
| Span validity | 1.00 | The same in both modes |
| Support precision | ≥ 0.95 | The same in both modes |
| Escalation precision | ≥ 0.70 | Per mode |
| Near-miss catch rate | reported | Silver only, from the frozen manifests, beside every planted near-miss |
| Refuting-citation precision | reported | The same in both modes |
| Decision accuracy per outcome, against B0 and B1 | reported | Per mode, beside B0 and B1 on the same cases |
| Red-flag false holds | reported, separately | Per mode |
| Retrieval recall | reported | PolicyLens only |
| Cost and latency per case | reported | Per system, with the calls cached and made |

**Not measured in read 2:** Cohen's κ. The gold holdout has one labeler (D-048), so dev's κ stands for the rubric (rounds 1, 2a and 2b; D-050). Also not measured: card F3's calibration and seed spread, which are dev-test measures (D-064).

## The system read

PolicyLens as it stands on main at this record's merge. The pipeline is card F3's PolicyLens row as frozen (`evals/row_freeze.json`, Nov 18), and its code is byte for byte as at `9d02944`, the commit that logged dev-test (`evals/results/2026-11-23-pipeline-dev-test`). Since then main changed:
- the evaluation's tooling;
- A12.1's probes;
- the read-2 scoring this record's PR adds (`eval/holdout.py`).

| Part | Setting |
|---|---|
| Tree | v1, `tree_sha256` c1bdb280…1faf62, frozen Nov 1 (D-032); red flags C4, C5, C6 (`red_flags.v1.json`, SHA-256 a7f4928a…593da8) |
| Retrieval | `hybrid_reordered`, k = 5, fusion pool 20 (D-039); BAAI/bge-m3 at 5617a9f61b02, 1,024 tokens, bf16; BAAI/bge-reranker-v2-m3 at 953dc6f6f85a |
| Extraction | `nvidia/nemotron-3.5-lightning:free` (D-057, Amendment 3), prompt `extract-v3`; 3 samples: sample 0 at the model's default temperature with no seed, then 0.7 with seeds 1 and 2; an unreadable answer retried once with seed 1000 + i |
| Stage 1 | verbatim at its offsets (D-004) |
| Stage 2 | `support-v1`: the onset-date check (D-043), then `policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a` (D-056), its weights checked against their hash |
| Decision | `pipeline-v4`: the decision rules v1 (D-054), `confidence-v1`, and rule 5 at D-055's 0.3161 |
| Modes | the pipeline runs gated; advisory comes from the same criterion results (`eval/holdout.advisory`, `decide.case_outcome`). On C11.1's logged ablation that gives the advisory arm's decisions on 160 of 160 cases |
| B0 | `baseline:b0-rules-v1`, rules `b0_rules.v2.json` (SHA-256 df8ca934…f9a5), as frozen (F3/b0) |
| B1 | `baseline:b1-direct-v1`: BM25 and one `nvidia/nemotron-3.5-lightning:free` call per case, prompt `extract-v3`, as frozen (F3/b1) |

- **The read checks the freeze itself, before it opens anything** (Track A's review). `holdout.run` checks every card row against `evals/row_freeze.json` (`row_freeze.check`; 11 of 11 rows frozen), and B0's rules against F3/b0's frozen file. On any difference it refuses before the models load and before any holdout file opens. That covers all three systems the read runs.
- **The read's `config.json` must show exactly these versions, models and hashes.** If any differs, the read stops, and this record is amended first, by PR with all three approving.
- **No setting changes** between this record's merge and the read.

## Changes since read 1

Read 1 ran at `fd63047` (Nov 8). Its system was `d3ca599`'s: `pipeline-v3`, stage 2 advisory with the pinned DeBERTa-v3-large NLI. These changes reached the system read 2 runs. Each has its record and its dev measurement.
- **C9.1's three `metrics.py` fixes** (#17, Track B's review), held until after read 1 as planned. They are `span_validity` refusing a repeated decision, `cost_and_latency` refusing a repeated or missing case, and `near_misses_planted` beside the catch rate. None changes a number on a valid run.
- **C10.1, the decision rules v1** (D-054, Nov 17): leaf status, readings, sample consensus, rules 1 to 4, the records request in Track A's words, and the care path asked for first.
- **C10.2, confidence v1 and the operating point** (D-055): the weakest structural component, and rule 5 at 0.3161 for verifier v1. That is the lowest threshold with no false approval in either dev pool, frozen at the row freeze.
- **C10.3, verifier v1** (D-056): DeBERTa-v3-base fine-tuned on silver train. It passes C9.3 on settled gold validation (0.079), and gates from Nov 17, after Track A's three conditions were met.
- **The extraction model stays the free Nemotron 3.5 Lightning** (D-057; Amendment 3, D-058, signed Nov 18). That settles the question read 1's record left to D-017's follow-up.
- **The policy page** is restored from the pinned text's hash (D-052). The text is unchanged.
- **The holdout silver and manifests** are re-frozen with the B9.2 rules (D-053).

**D-048 and read 1's record:** every change to C10.1–C10.3 after the steward's labeling session is listed here with its reason. Tracks A and B sign off on them by approving this record.

**§11.3, step 4 (changes influenced by read 1's results):** the steward states that none of the changes above was influenced by read 1's results. Each was chosen on dev numbers, which its record gives.

## Known limits read 2 is read with (fixed before the read)

1. **Advisory's zeros are by construction** (D-047, Track A's addition 1). While stage 2 is advisory, every case escalates or gets a records request. A clearly documented, approvable case escalates too, and a case with a clearly documented red flag escalates, as every case does. A coverage of 0 and no false approvals is not a measured safety result.
2. **Why advisory.** No card F2 row is eligible: every support precision's Wilson lower bound is below 0.95 (C11.1). Verifier v1's dev-test disagreement is 0.101.
3. **D-056's two known limits.** On settled gold validation, verifier v1 accepts 9.8% of the spans people rejected (16/164, [6.1%, 15.3%]). Its disagreement's interval reaches 10.3% (51/644 = 0.079 [0.061, 0.103]).
4. **The seed spread on the near-miss slice** (B11.1, `2026-12-01-b11.1-stratified-dev-test-r2`). On dev-test's 35 planted near-misses, v1's three seeds catch:
   - 25/35 [0.549, 0.837] for the deployed seed, s20261030;
   - 16/35 and 23/35 for the other two.

   A single seed's slice number is wide. Read 2 reports the deployed seed's.
5. **Extraction limits coverage** (D-058, F-010). Extraction is the free fast model, not the one the specification first named. On dev-test the gated pipeline approves none of the 40 gold cases, where gold approves 9, and none of the 40 silver cases, where silver approves 7.
6. **The 5% bound can't be certified** (D-045, read 1's record).
   - With no false approval among *n* approvals, the Wilson upper bound is 3.84/(*n* + 3.84), so 5% needs at least 73 approvals.
   - Silver dev approves about 23% of cases, and the gated pipeline approves 0 to 2 of 40 on dev.
   - So read 2 reports the observed count, its interval, and this limit beside the target. It doesn't claim the target.
7. **The silver–gold outcome gap** (B10.2, a dev number fixed before the read).
   - **Dev-test,** the out-of-sample part: outcomes agree on 39 of 40 cases, statuses on 397 of 400 (κ 0.989). Silver approves 1 of its 10 approvals where gold doesn't.
   - **Validation** agrees on 40 of 40. Both sides there follow Track A's Nov 9 rulings, so it isn't independent.
   - So a false-approval count on the silver holdout can misstate gold's by about one approval in ten.
8. **Read 1's and read 2's silver numbers aren't directly comparable** (D-053). Read 1 scored the Nov 4 silver, and read 2 scores the re-frozen silver:

   | File | Read 1 (Nov 7 freeze) | Read 2 (re-frozen Nov 14) |
   |---|---|---|
   | `data/gold/silver_holdout.jsonl` | `533083c4…d6d3ef` | `f8077c33…8989c4` |
   | `data/cases/holdout/manifests.jsonl` | `f2d681da…9afd0` | `9d99682d…178b52` |
9. **Run-to-run noise** (A12.1, `2026-12-02-robustness-pipeline-validation-silver-vs-resample`).
   - Two fresh draws of the pipeline on the same day, on silver validation, disagree on 97 of 400 statuses and 4 of 40 outcomes.
   - Each draw approves 0 to 2 cases, a different one each time.
   - A read is one draw. With read 1's answers reused (settlement 6), read 2's draw is read 1's.
10. **Robustness** (A12.1, D-063). Typos and layout edits move the pipeline no more than that noise, and none gives a false approval. Section order is a hint above it. Read 2 doesn't probe.
11. **One labeler on the gold holdout:** the steward (D-048). There is no κ on those labels. A criterion below κ 0.70 on dev is reported as a limitation, with its κ (D-050).
12. **C2's one-quote rule** (D-040, D-045). A case whose only evidence of four weeks of care is a rendered care plan or medication course gets a records request, even when a note elsewhere says the symptoms persist. That is 15 of 200 silver dev cases.
13. **The holdout's near-miss template `F-SESSIONS-SO-FAR`** counts sessions without dates. It carries Storyboard B's mechanism in a form dev-test's `F-TIMING` doesn't (difficulty taxonomy), so it is the generalization the holdout tests.

## Disclosures this read is interpreted with

Every disclosure in read 1's record applies, and the datasheet's table (`docs/datasheet.md`, Track B) is the full list. Two rows came after read 1, at B12.1. Their first three columns are copied here word for word:

| Date | What | Who it affects | Record |
|---|---|---|---|
| 2026-11-14 | The holdout silver labels and manifests were regenerated with the B9.2 rules, by a person, with nobody opening them, as a recorded re-freeze (D-053, PR #42). Only those two files changed. Their old and new hashes are under `refrozen` in the freeze record. The holdout's own near-miss templates were never audited by people (the fixes were found on train) | Holdout silver results: read 1 scored the Nov 4 silver and read 2 scores the re-frozen silver, so their silver numbers aren't directly comparable | D-053; `data/splits/holdout_hashes.v1.json` |
| 2026-11-28 | The realized stress mix in dev (B12.1, from the generation records) misses one target: contradictions are planted in 5 of 120 train cases, 5 of 80 validation and 4 of 80 dev-test, against 10%. Every other hard injection is within two points of its target. Dev-test's clean share is 5% (target 15%), because compound negation counts as a hard injection there. The holdout's realized rates aren't measured (D-008) | Any result on the contradiction slice (small), and any reading of dev-test as "mostly clean" | `docs/datasheet.md`, §3.2 |

**The silver audit's headline, re-derived for this record** (Track B's review). The datasheet's Nov 12 row gives the audit's outcome-change rate as 0 of 80 (Wilson upper 0.046). That was derived with the decision rules before C10.1. Re-derived on Dec 3 with the rules read 2 runs (`decide.status_outcome` at this record's commit), it is still 0 of 80 (Wilson upper 0.046): `uv run python -m policylens.labels.audit report --round reaudit --tree data/criteria/criteria_tree.v1.json`.

Checked against the datasheet again at merge (Dec 4): `docs/datasheet.md` hasn't changed since these rows were copied.

## What dev-test leads us to expect

These are not claims, and nothing is tuned on them. They are fixed here so that read 2 can't be read selectively. For PolicyLens on dev-test (`2026-11-23-pipeline-dev-test`):

| | Gold | Silver |
|---|---|---|
| Span validity | 529/529 = 1.000 | 527/527 = 1.000 |
| Support precision | 256/305 = 0.839 [0.794, 0.876] | 273/324 = 0.843 [0.799, 0.878] |
| Evidence recall | 494/926 = 0.533 | 472/898 = 0.526 |
| Escalation precision (gate and advisory alike: no approvals) | 19/39 = 0.487 [0.339, 0.638] | 13/36 = 0.361 [0.225, 0.524] |
| Refuting-citation precision | 89/107 = 0.832 | 76/102 = 0.745 |
| Approvals (gate) | 0 of 40 (gold approves 9) | 0 of 40 (silver approves 7) |

- **Track C expects:** span validity met, and evidence recall, support precision and escalation precision missed. Each is reported as measured, beside its target.
- **Read 1 measured the same extraction on the holdout.** Read 2's citation metrics differ from read 1's only through the verifier, the rules and the silver re-freeze.

## How it is run

- **The runbook** is `docs/specs/holdout-read.md`, "Read #2". It covers the read clone on main's head and synced to the lock, the verifier checkpoint from the `verifier-v1` release, and the LLM cache left as it is.
- **Sending the holdout to the extraction model** is as for read 1 (NDA §3): during the read, holdout case text goes only to the pinned OpenRouter model. That is B1's 240 new calls, plus any PolicyLens call not cached. No label, manifest or result goes to any model or service.
- **If the free endpoint is gone.** If OpenRouter retires or caps `nvidia/nemotron-3.5-lightning:free` before the read, the read stops. Moving extraction off it, even to the same model's paid endpoint, needs another amendment first (D-058).
- **No holdout read is served.** The review page serves one logged dev run (D-059). Serving read 2's decisions would need a record of its own.
- **The results are committed** under `evals/results/<date>-read-2/` with the log. They stay confidential under the NDA (item C2) until they are reported (§11.3, step 5).
- **After the read,** any change to the system that read 2's results influence is noted in the report, as for read 1.
