# D-034: The imaging order's code-written lines use two wording banks, one for the partitions where systems are tuned and one for the partitions where they are scored

- **Status:** Accepted. Its bullet "The red-flag screen line is dropped" is superseded by D-036 (Nov 1).
- **Date:** 2026-10-31
- **Decided by:** Track B (data steward); approved by Track C with four conditions

## Context
- **What Track C found (G1, Phase 2 checkpoint).** B0 rules v0, tuned on validation, nearly matched silver there. The lines code writes into every order came from small fixed phrase sets, and a regex read them.
- **How much rests on them.** On the 200 silver dev cases, 913 of the 1,447 `MET`/`NOT_MET` labels were settled only by code-written text (C8, C10 and C12 almost entirely).
- **Why a bigger list isn't enough.** A fixed set of phrasings stops being a test once someone tunes on it, however large the set is.

## Decision
- **One list, two banks.** Each value's wordings are written as one list. Code deals the list, by a seeded hash of each wording (`order-banks-v1`), into two halves:
  - bank A for train and validation, where systems are tuned;
  - bank B for dev-test and the holdout, where they are scored.

  The values covered are the header, study, indication, ordering provider, clinical-question label and value, prior imaging and signature (`policylens/data/notes/order.py`, `WORDINGS`).
- **Same structure in both banks.** Layout (fielded form or one prose paragraph, about 30% prose) and field order are drawn per case, independently of the bank. Omissions and statuses don't depend on the bank either. So both banks get the same mix and the same rates; only the words differ.
- **Only real order-form wording.** No wording is written to dodge a regex.
- **Systems tune on bank A only (Track C's condition).** That means train and validation. Dev-test and the holdout are for reported numbers.
- **What stays the same:**
  - **The PT summary stays canonical** (D-015). The B0 report splits its numbers by note text and code-written text instead.
  - **The red-flag screen line is dropped.** Rubric v1's Q4 makes any documented screen refute every red-flag leaf.

## Alternatives considered
- **Larger shared banks, with no partition split:** a rule tuned on validation would still have seen every wording it is scored on.
- **Varying the PT summary too:** that needs D-015 amended. A structured record that reads the same every time is fair to read with a rule.

## Consequences
- **Data.** Dev is rebuilt from the committed files with 0 model calls (`order --partition <p>`): only the order document, its spans and the generation record's `order_layout` change, and `order_screened` goes. The holdout is rebuilt the same way by a person, with `order --partition holdout`, outside Claude Code.
- **Silver.** Silver dev labels cite the old order documents until silver is rewritten on tree v1 (G3).
- **Track C** retunes B0 on validation (bank A) and reports from dev-test (bank B). Its `b0_rules.v0.json` order patterns no longer match dev-test.
- **PT-missing copies** inherit their source's new order, so they are made after this rebuild.
- **Bank sizes.** Each bank has 3 or 4 wordings per value (the NM-ORD ones too). The NM-ORD templates run only in dev-test and the holdout, so their bank-A halves are never used.
