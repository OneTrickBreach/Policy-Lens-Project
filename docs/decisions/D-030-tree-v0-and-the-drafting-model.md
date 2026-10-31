# D-030: Tree v0 comes from the steward's list; the free Nemotron 3.5 Super drafts alongside

- **Status:** Proposed. Accepted once Track B and Track C agree. The contract question below is settled.
- **Date:** 2026-10-30; contract question settled 2026-10-31
- **Decided by:** Track A (policy steward)

## Context
- **PLAN.md's A6.2** has an LLM draft tree v0, and the steward signs off every node at A7.1.
- **The contract's feature F1** (Appendix A §2) outputs "an LLM-drafted AND/OR tree", and names no model. Spec F2 and card F1 name Nemotron 3 Super. Card F1 (field 10) adds that replacing the LLM drafting with another method needs a signed amendment.
- **Who keys on the IDs.** Track B's labels and manifests, Track C's B0 rules and runs, and the rubric all key on criterion IDs. Card F1 calls the tree "the most shared output in the system": renaming a leaf or rewording a claim touches all of them.
- **The steward's list** (`data/criteria/draft.md`) was drafted with Claude Code (an Anthropic model, outside the pipeline), then checked by the steward. It has had three independent reviews, and its outcomes have been run through Track C's tree walk. The review changes (C14, C15, and the C2 and C12 claims) still need the steward's re-check.
- **The model.** Nemotron 3 Super has no free endpoint (D-017), and no paid extraction model is approved (D-023). Gemma may never draft criteria (D-010).

## Decision
- **Tree v0** is the steward's list placed verbatim in the pinned policy by `criteria/tree.py`: `criteria_tree.v0.json` and `red_flags.v0.json`.
- **The free Nemotron 3.5 Super** (role `extraction_free_candidate`) drafts the tree alongside it, with `criteria/extract.py`.
  - **Prompt work** saw only the validation text (card F1).
  - **The prompt is frozen** at `criteria-draft-v3`; nothing changed after the full policy was drafted.
  - **Placement.** Clauses are placed by exact, unique match, not by model-reported offsets as card F1 describes. Unique placement rejects a mislocated clause, and models count characters badly.
- **The drafts and their comparison** with v0 (`data/criteria/drafts/`) are input for the steward's A7.1 sign-off.
- **Not card F1's experiment.** Card F1 (Week 9) draws new samples with the frozen prompt, using `extract --samples 3 --sample-offset 3`. Those are samples 3–5, at temperature 0.7 with seeds 3–5. They have new cache keys, so they are never these drafts replayed. They are judged shuffled and anonymized.

## Settled: this meets the contract
- **The question.** Does a shipped tree drafted with Claude and checked by the steward meet F1's "LLM-drafted tree"? CLAUDE.md requires flagging anything that could change the specification, so this record first left it open, with three options: this meets F1, recorded in writing; v1 is built by editing the Nemotron draft at sign-off; or a signed amendment (Contract Clause 6).
- **Decided (originator, Oct 31, after discussing it with the team): it meets F1.** This is the written record. No amendment is needed, and v1 is not rebuilt from the Nemotron draft.
- **Why.**
  - F1 outputs "an LLM-drafted AND/OR tree" and names no model. Claude is an LLM, and it drafted the list.
  - F1's human step, the steward's sign-off on every node, still happens at A7.1.
  - The system's own drafter (`criteria/extract.py`) is still built, and card F1 still measures it in Week 9. The drafting is still done by an LLM, so card F1's field 10 (replacing LLM drafting with another method needs an amendment) does not apply.
- **Track B and Track C** confirm by accepting this record.

## Alternatives considered
- **v0 as Nemotron's draft** (PLAN.md's wording): its IDs and types would differ from the checked list. Every track would build on an unchecked tree, then rework at v1. Of the three full drafts, two were unreadable JSON. The valid one has 6 leaves.
- **Paid Nemotron 3 Super:** the model spec F2 and card F1 name, at under $0.10 for three drafts, but no paid extraction model is approved (D-023). It can replace the free draft once one is.

## Consequences
- **Stable IDs.** Track B and Track C build on IDs that v1 keeps, unless the sign-off changes them.
- **Card F1's judges have now seen these drafts.** The steward is one of them, so blinding to Nemotron's style is weaker in Week 9. Card F1 already lets the second judge's call stand where the policy's wording doesn't settle a disagreement.
- **PLAN.md §12 (A6.2)** says the LLM drafts v0. This record covers the difference until PLAN.md is updated.
