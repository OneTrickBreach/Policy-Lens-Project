# Holdout read #1: pre-registration (draft)

- **Status:** Draft. Track C completes the system section before the read. The team merges it by PR with all three approving before the read (PLAN.md §11.3, step 1). Read #1 is due by Nov 10.
- **Evaluation steward:** Track C, who runs the read by hand, outside Claude Code (§11.3, step 2).

## What read #1 measures

Retrieval and citation only (§11.3, step 3). Outcomes, coverage and the false-approval rate wait for read #2.

| Metric | Definition | Target (contract specification §4) |
|---|---|---|
| Evidence recall | gold spans the system cites, per criterion and overall (`metrics.evidence_recall`) | ≥ 0.85 |
| Span validity | cited spans stage 1 confirms again, verbatim at their offsets | 1.00 |
| Support precision | `ENTAILED` verdicts from a real stage-2 verifier that a gold span confirms (`metrics.support_precision`) | ≥ 0.95 |
| Refuting-citation precision | `REFUTES` spans shown to reviewers that a gold span confirms | reported |
| Retrieval recall | gold spans in some top-5 chunk retrieved for their criterion (`metrics.retrieval_recall`, C8.4) | reported |

- **On both holdouts, apart:** the 40 gold holdout cases and the 200 silver holdout cases. Gold and silver are never pooled.
- **With the intervals:** every proportion carries its Wilson 95% interval. A target counts as met only if the whole interval clears it (specification §4).
- **Every number is reported,** met or not. A missed target is reported, not dropped (contract, "Honest reporting").
- **Not read:** case outcomes, coverage, decision accuracy, the false-approval rate, escalation precision, red-flag false holds, cost and latency. All of them wait for read #2.

## The system read

To be filled in before the read:
- the commit SHA, with a clean tree;
- tree v1's `tree_sha256` and `red_flags.v1.json`;
- the extraction model and prompt version, the retrieval mode and k, the stage-2 version and the NLI model's revision, and the pipeline version.

No setting changes between this record's merge and the read.

**Read #1 doesn't wait for the row freeze.** The freeze (experiment cards, rule 10; D-042) comes before dev-test is labeled further or scored, and three of Track C's rows freeze only after C10.1–C10.3 (Week 10). Read #1 reads the holdout with the system as it stands at this record's commit. Any later change that read #1's results influenced is noted in the report (§11.3, step 4), and the row freeze record lists it.

## How it is run

- The holdout loader (`eval/holdout.py`, C9.4) opens holdout files only when `POLICYLENS_HOLDOUT_READ=read-1` is set, and appends each read to `evals/holdout_reads.log`.
- The results are committed under `evals/results/` with their config and metrics.
- **After the read,** any change to the system that read #1's results influenced is noted in the report (§11.3, step 4).

## Disclosures this read is interpreted with

Every disclosure in the datasheet (`docs/datasheet.md`, Track B) applies, and each is restated here. When this record leaves draft, the list is checked against the datasheet again.
- **D-028:** the holdout's red-flag membership was visible to the team from Oct 29 to Oct 30, through PR #1. No system ever read it.
- **D-033:** Track C's session read the validation concept manifests while tuning B0 rules v0. Validation labels by Track C's labeler are flagged as unblinded, and blind labels come first wherever both exist. B0's validation numbers are tuning numbers only.
- **The silver audit (Nov 1, `docs/specs/silver-audit.md`):** it checks 80 silver train cases and no holdout case, since reading holdout silver would mean people reading holdout text outside the scheduled reads (D-008). Holdout silver's error rate is estimated from train's.
- **D-042:** round 1 labeled 20 dev-test gold cases before the row freeze. Each row's frozen files are leak-checked against those charts before dev-test is scored, and exposed and unexposed cases are reported apart. Read #1 doesn't score dev-test.
- **D-034:** code-written chart lines (the imaging order, the red-flag screen, the PT summary) use a small fixed set of phrasings. The order's lines are dealt into a tuning bank and a scoring bank; the PT summary stays canonical.
- **C10's established-diagnosis branch (Nov 3, `docs/specs/silver-labels.md`):** both order wordings that only characterize an established diagnosis were dealt to the tuning bank (D-034). So no holdout order carries one, and read #1's C10 numbers say nothing about that branch.
- **D-045:** after the Nov 3 silver update, silver dev approves 46 of 200 cases (23%). Read #1 doesn't measure approvals; the section below records what this means for read #2.
- **Standing:** the gold labelers know the injection template catalog exists, and all three review or build from it. The paper cases were written by the Track B owner, who also labels them, and a Track A member labels 4 of them before reading the taxonomy (the labeling guide's Section 5). The paper cases are the 10 in `docs/labeling-paper-cases.md`, outside the holdout.

## Recorded now for read #2 (D-045)

Read #1 doesn't test the false-approval bound, but its arithmetic is fixed here, before any holdout read.
- **What 5% takes.** With no false approval among *n* auto-approved cases, the Wilson upper bound is 3.84/(*n* + 3.84). Certifying 5% needs at least 73 approvals with none false (74 gives 4.9%), or 110 with one: 37% of 200.
- **What the silver holdout allows.** It has 200 cases (contract specification), kept as generated (D-031). About 23% of silver is approvable: 46 of 200 silver dev cases, after Track A's part-2 review and D-040's one-quote rule for C2.
  - So even a system that approves every approvable case would reach about 46 approvals, and an upper bound of about 7.7%.
- **The claim for read #2:** at about 23% approvable, the silver holdout can't show the false-approval rate is 5% or less, even with no false approval. Read #2 reports the observed count, its Wilson interval, and this limit, beside the target. It doesn't claim the target, and card F3 selects by its ladder alone (rule (b)).
- **F3's limitation, stated with it:** C2's one-quote rule. A case whose only evidence of four weeks of care is a rendered care plan or medication course goes to a records request, even when a note elsewhere says the symptoms persist. All 15 approvals lost on silver dev (61 to 46) come from it.
