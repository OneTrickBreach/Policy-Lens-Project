# Holdout read 1: pre-registration (draft)

- **Status:** Draft, for the team's approval. The team merges it by PR with all three approving before the read (PLAN.md §11.3, step 1); the merge changes this line to "Merged <date>, all three approving", which the holdout loader checks. Read 1 is due by Nov 10.
- **Evaluation steward:** Track C, who runs the read by hand, outside Claude Code (§11.3, step 2).

## What read 1 measures

Retrieval and citation only (§11.3, step 3). Outcomes, coverage and the false-approval rate wait for read 2.

| Metric | Definition | Target (contract specification §4) |
|---|---|---|
| Evidence recall | gold spans the system cites, per criterion and overall (`metrics.evidence_recall`) | ≥ 0.85 |
| Span validity | cited spans stage 1 confirms again, verbatim at their offsets | 1.00 |
| Support precision | `ENTAILED` verdicts from a real stage-2 verifier that a gold span confirms (`metrics.support_precision`) | ≥ 0.95 |
| Refuting-citation precision | `REFUTES` spans shown to reviewers that a gold span confirms | reported |
| Retrieval recall | gold spans in some top-5 chunk retrieved for their criterion (`metrics.retrieval_recall`, C8.4) | reported |

- **On both holdouts, apart:** the 40 gold holdout cases and the 200 silver holdout cases. Gold and silver are never pooled.
- **The silver half scores the silver holdout labels as hashed at the freeze (B9.3).** PR #12's review found two silver rule faults that apply to those labels: C4's bone-risk pattern matches a mention of a risk, not the risk itself, and C6's normal-exam pattern also matches "abnormal". Track B's fixes, followed by a re-run and re-hash of the holdout silver, land before the freeze. If they don't, read 1 reports its silver C4 and C6 numbers as scored on labels with that known issue.
- **With the intervals:** every proportion carries its Wilson 95% interval. A target counts as met only if the whole interval clears it (specification §4).
- **Every number is reported,** met or not. A missed target is reported, not dropped (contract, "Honest reporting").
- **Not read:** case outcomes, coverage, decision accuracy, the false-approval rate, escalation precision, red-flag false holds, cost and latency. All of them wait for read 2.

## The system read

PolicyLens as it stands on main from `d3ca599` (Nov 3), the commit that merged C9.2 to C9.4. Its dev result is `evals/results/2026-11-03-pipeline-v1-validation-silver-advisory/`.

| Part | Setting |
|---|---|
| Tree | v1, `tree_sha256` c1bdb280…1faf62, frozen Nov 1 (D-032); red flags C4, C5, C6 (`red_flags.v1.json`, SHA-256 a7f4928a…593da8) |
| Retrieval | `hybrid_reordered`, k = 5, fusion pool 20 (D-039); BAAI/bge-m3 at revision 5617a9f61b02, 1,024 tokens, bf16; BAAI/bge-reranker-v2-m3 at 953dc6f6f85a |
| Extraction | `nvidia/nemotron-3.5-lightning:free`, prompt `extract-v3` (the request date, D-043); 3 samples: sample 0 at the model default, then temperature 0.7 with seeds 1 and 2 |
| Stage 1 | verbatim at its offsets (D-004) |
| Stage 2 | `support-v1`: the onset-date check on temporal leaves (D-043), then MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli at b3546ea6b034, the span's own sentence as context |
| Pipeline | `pipeline-v3`: code cites recent onsets (D-043); stage 2 advisory (D-047) |

- **The read runs at main's head on the day,** so the pre-registration's merge is in it. Its `config.json` must show exactly these versions, models and hashes. If any differs, the read stops and this record is amended first, by PR with all three approving.
- **No setting changes** between this record's merge and the read.
- **The extraction model is D-017's dev-loop model,** `nvidia/nemotron-3.5-lightning:free`, not the one the contract's specification names (F2, NVIDIA Nemotron 3 Super). D-017 leaves open whether extraction pays for Nemotron 3 Super or F2 is amended. That is settled before read 2's pre-registration merges: D-017's follow-up decides it, with a signed amendment if F2 changes.
- **Since `d3ca599`,** main changed the evaluation's tooling, not the system.
  - What changed (E9.3, Nov 4): the 95% interval's z is a fixed constant, so intervals agree to the last digit on every machine, and dev runs record their seed and environment.
  - What didn't: the pipeline, its prompts and models, the tree, the metrics and the holdout loader are byte for byte as at `d3ca599`.

**Read 1 doesn't wait for the row freeze.** The freeze (experiment cards, rule 10; D-042) comes before dev-test is labeled further or scored, and three of Track C's rows freeze only after C10.1–C10.3 (Week 10). Read 1 reads the holdout with the system as it stands at this record's commit. Any later change that read 1's results influenced is noted in the report (§11.3, step 4), and the row freeze record lists it.

**The steward reads 40 holdout charts before those rows freeze.** Labeling the gold half (below) means Track C's owner reads every gold holdout chart by hand while C10.1–C10.3 are still being built. The team chose to disclose this rather than freeze those rows first (Track A as originator, Nov 4). Freezing first would pull the fine-tuned verifier, due Nov 17 under the contract, ahead of the session. NDA §3 makes the steward the only one who opens the holdout, so this exposure is part of the signed design, and disclosure is the remedy.
- **If C10.3's training set is fixed by the session,** its SHA-256 is committed before the session opens anything.
- **After the session,** every change to C10.1–C10.3 goes into read 2's pre-registration with its reason, signed off by Tracks A and B.

## How it is run

- **The runbook** is `docs/specs/holdout-read.md`.
- **Sending the holdout to the extraction model.** The read sends every holdout chart to the pinned extraction model on OpenRouter, as every pipeline run does. The NDA allows exactly that (section 3, "The holdout"): during each scheduled read, the pipeline may send holdout case text to its pinned OpenRouter models, as that text is synthetic. Nothing else confidential goes to any model or external service, so the read sends no label, manifest or result.
  - **The free endpoint may keep prompts,** and section 3 allows it: the text is synthetic case text only, it goes to the pinned models only, and only during the read. No paid endpoint is needed (Track A as originator, Nov 4).

### The gold half: labeled as the read's first step

The 40 gold holdout cases have no labels yet. The steward labels them by hand as the read's first step. Under NDA §3 that is the steward's opening of the holdout: Track C's owner alone, at the read, after this pre-registration (Track B's proposal; Track A as originator, Nov 4). The conditions:
- **This record is merged before the labeling tool opens anything.** The loader refuses a draft.
- **Every open goes through the loader** (`eval/holdout.py`) and is logged in `evals/holdout_reads.log` under read 1. The tool (Track B, D-048) calls the loader and copies none of its checks.
- **The tool calls no model.** Labels come from the person (D-007, D-020).
- **The labels follow rubric v1, with D-040 and D-044,** as the dev labels do.
- **They are sealed, and `data/gold/holdout.jsonl` is added to `data/splits/holdout_hashes.v1.json`,** before any read 1 metric runs. The loader won't open a label file the hashes don't list.
- **One window, ending by Nov 10.**
- **One labeler.** The holdout's gold labels come from one person, so no agreement is measured on them. Dev's agreement (κ per criterion, rounds 1 and 2a; round 2b after the row freeze) stands for the rubric.

- The holdout loader (`eval/holdout.py`, C9.4) opens holdout files only when `POLICYLENS_HOLDOUT_READ=read-1` is set, and appends each read to `evals/holdout_reads.log`.
- The results are committed under `evals/results/` with their config and metrics.
- **After the read,** any change to the system that read 1's results influenced is noted in the report (§11.3, step 4).

## Disclosures this read is interpreted with

Every disclosure in the datasheet (`docs/datasheet.md`, Track B) applies, and each is restated here. When this record leaves draft, the list is checked against the datasheet again.
- **D-028:** the holdout's red-flag membership was visible to the team from Oct 29 to Oct 30, through PR #1. No system ever read it.
- **D-033:** Track C's session read the validation concept manifests while tuning B0 rules v0. Validation labels by Track C's labeler are flagged as unblinded, and blind labels come first wherever both exist. B0's validation numbers are tuning numbers only.
- **The silver audit (Nov 1, `docs/specs/silver-audit.md`):** it checks 80 silver train cases and no holdout case, since reading holdout silver would mean people reading holdout text outside the scheduled reads (D-008). Holdout silver's error rate is estimated from train's.
- **D-042:** round 1 labeled 20 dev-test gold cases before the row freeze. Each row's frozen files are leak-checked against those charts before dev-test is scored, and exposed and unexposed cases are reported apart. Read 1 doesn't score dev-test.
- **D-034:** code-written chart lines (the imaging order, the red-flag screen, the PT summary) use a small fixed set of phrasings. The order's lines are dealt into a tuning bank and a scoring bank; the PT summary stays canonical.
- **C10's established-diagnosis branch (Nov 3, `docs/specs/silver-labels.md`):** both order wordings that only characterize an established diagnosis were dealt to the tuning bank (D-034). So no holdout order carries one, and read 1's C10 numbers say nothing about that branch.
- **D-044's `NOT_DOCUMENTED` branch for C10 (Nov 3):** a clinical question about the presenting complaint alone (the cause of sciatica, back pain or plain leg numbness) never occurs in a generated order, since every question the generator writes names a diagnosis, a red-flag finding or a treatment decision. So read 1's C10 numbers say nothing about that branch. Its `MET` branch does occur.
- **The holdout's template disjointness check (Nov 1, `docs/specs/template-disjointness.md`):** a person-run count found no exact duplicate and 3 close matches (token overlap 0.8 or more) between holdout template quotes and dev note sentences. Nobody inspected the close matches, so nobody read holdout text outside a scheduled read (D-008). Up to 3 holdout template quotes may sit close to dev wording, which could help a system tuned on dev; exact reuse is ruled out.
- **D-045:** after the Nov 3 silver update, silver dev approves 46 of 200 cases (23%). Read 1 doesn't measure approvals; the section below records what this means for read 2.
- **D-047 (C9.3, measured before this read, as the contract's meeting notes require):** stage 2 disagrees with gold support labels on 43% [39%, 47%] of gold validation spans (round 1, provisional) and 56% of silver ones, so it is advisory. Read 1's support precision measures that same stage 2. Its verdicts are unchanged by the advisory mode, which only stops it approving cases.
- **The steward labels the gold holdout and builds Track C's later rows** (above, "The steward reads 40 holdout charts"). Read 2 is interpreted with every change to C10.1–C10.3 listed in its pre-registration.
- **Standing:** the gold labelers know the injection template catalog exists, and all three review or build from it. The paper cases were written by the Track B owner, who also labels them, and a Track A member labels 4 of them before reading the taxonomy (the labeling guide's Section 5). The paper cases are the 10 in `docs/labeling-paper-cases.md`, outside the holdout.

## Recorded now for read 2 (D-045)

Read 1 doesn't test the false-approval bound, but its arithmetic is fixed here, before any holdout read.
- **What 5% takes.** With no false approval among *n* auto-approved cases, the Wilson upper bound is 3.84/(*n* + 3.84). Certifying 5% needs at least 73 approvals with none false (74 gives 4.9%), or 110 with one: 37% of 200.
- **What the silver holdout allows.** It has 200 cases (contract specification), kept as generated (D-031). About 23% of silver is approvable: 46 of 200 silver dev cases, after Track A's part-2 review and D-040's one-quote rule for C2.
  - So even a system that approves every approvable case would reach about 46 approvals, and an upper bound of about 7.7%.
- **The claim for read 2:** at about 23% approvable, the silver holdout can't show the false-approval rate is 5% or less, even with no false approval. Read 2 reports the observed count, its Wilson interval, and this limit, beside the target. It doesn't claim the target, and card F3 selects by its ladder alone (rule (b)).
- **F3's limitation, stated with it:** C2's one-quote rule. A case whose only evidence of four weeks of care is a rendered care plan or medication course goes to a records request, even when a note elsewhere says the symptoms persist. All 15 approvals lost on silver dev (61 to 46) come from it.
