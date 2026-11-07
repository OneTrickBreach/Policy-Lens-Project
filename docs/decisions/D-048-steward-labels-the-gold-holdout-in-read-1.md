# D-048: The evaluation steward labels the 40 gold holdout cases by hand, as read 1's first step

- **Status:** Accepted (Nov 7). Track A confirmed it as originator on Nov 4, with the conditions below. Track C agreed to the tool calling `eval/holdout.py` on Nov 7 (PR #16).
- **Date:** 2026-11-04
- **Decided by:** the team; Track A as originator (contract, "Confirmations")

## Context
- **The contract asks for 40 gold holdout cases labeled by hand** (specification §3), frozen by Nov 10 with read 1. Read 1's loader opens only files in the freeze record, so the gold labels must be sealed and hashed before read 1's metrics run.
- **NDA §3:** only the evaluation steward opens the holdout, by hand, at the two scheduled reads, after the claims are pre-registered. Automated tools never read or write it, and every read is logged.
- **PLAN.md §9.5 step 4 and labeling guide §2 went further.** They had all three of us label holdout cases in separate sessions. That puts two more people in the holdout, outside the reads, which the NDA doesn't allow.
- **The steward's rows aren't all frozen.** Read 1's pre-registration doesn't wait for the row freeze, and three of Track C's rows (C10.1–C10.3) freeze in Week 10.

## Decision
- **The evaluation steward labels all 40 gold holdout cases by hand, as read 1's first step** (option 1, with Track A's choice (b)).
- **Through the read-1 loader only** (`policylens/labels/holdout_labels.py`, `docs/specs/holdout-labels.md`). Every open goes through `eval/holdout.HoldoutRead("read-1")`, so:
  - the read is named twice;
  - it's refused inside Claude Code;
  - read 1's pre-registration must be merged, so PR #11 merges before the tool opens anything;
  - the working tree must be clean, and each file the frozen one;
  - each open is logged in `evals/holdout_reads.log`.
- **Sheets sit in the guarded tree** (`data/cases/holdout/labeling/<steward>/`, git-ignored), and show no silver label and no manifest.
- **The tool calls no model.** Stage 1 is a string check.
- **Under rubric v1 with D-040 and D-044** (labeling guide §6). The tool refuses until both records are merged.
- **Sealed and hashed before any read 1 metric:** `seal` writes `data/gold/holdout.jsonl` only when all 40 cases are complete on every leaf. `hash-holdout` then adds its SHA-256 to the freeze record, and that commit lands before read 1's metrics run.
- **One window, ending by Nov 10.** The tool refuses after that date, and won't export over a started session.
- **The exposure is disclosed.** The steward reads 40 holdout charts by hand before C10.1–C10.3 freeze. Every later change to those rows goes into read 2's pre-registration, signed off by Tracks A and B (§11.3 step 4; Track A's condition, as in read 1's pre-registration).

## Alternatives considered
- **All three label in reserved sessions** (PLAN and the guide as written): it needs a signed amendment to NDA §3, and puts two more row owners in the holdout before read 2.
- **Leave gold holdout labels until read 2:** it misses the specification's Nov 10 milestone, and read 1 couldn't score gold.

## Consequences
- **PLAN.md §9.5 step 4 and labeling guide §2** now say this (this change).
- **`hash-holdout`** adds `data/gold/holdout.jsonl` to the freeze record once it exists. After the freeze it adds nothing else, and refuses if any frozen file changed (B9.3).
- **The sealed labels are committed with their hash,** in one commit with the record, as D-031 commits the frozen files. So read 2 can open them from a fresh read clone, and they don't depend on one laptop.
- **Read 1's pre-registration** (PR #11) states the labeling step, NDA §3's allowance for the pinned OpenRouter models, and this exposure.
- **No κ on the holdout:** it's single-labeled, as PLAN always planned. Agreement comes from the shared 30.
- **The datasheet** states it with the disclosures.
