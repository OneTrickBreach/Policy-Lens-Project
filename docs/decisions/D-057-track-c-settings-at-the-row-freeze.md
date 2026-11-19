# D-057: Track C's settings at the row freeze: the extraction model, F2's context width per row, and the judge at fp4

- **Status:** Accepted (Nov 17) by Track C for its own rows: F2/deep, F2/foundation, F3/b1 and F3/policylens. Track B approved PR #49, which carries it, and Track A agreed to decisions 2 and 3 in its review of PR #49 (Nov 17). Decision 1 departs from the signed specification (Appendix A §2). It holds for the reported numbers only once Amendment 3 is signed by all three, before read 2's pre-registration. **Signed Nov 18 by all three (D-058, PR #55, change request #54), so decision 1 holds.**
- **Date:** 2026-11-17
- **Decided by:** Track C

## Context
- **The row freeze is Nov 17** (D-042). A row freezes once its settings are chosen on validation (`docs/specs/eval.md`). Three of Track C's settings were still open:
  - **The extraction model.** F3/b1 and F3/policylens "freeze after the extraction model is decided (D-017)". D-017 put the roles on OpenRouter's free tier "for now". `pipeline.ROLE` and `b1_naive.ROLE` are `extraction_fast` (free Nemotron 3.5 Lightning) "until the team picks". Every logged run and every replay recording uses it.
  - **F2's context width.** Card F2, field 5 gives every candidate "the span's sentence plus one sentence on either side". The same card lists width among the baseline's trials (field 5: "3 hypothesis templates × 2 context widths × 2 verdict mappings"). C10.3's verifier trained at width 0, the width the pipeline sends. Track A's trial spec (`docs/specs/f2-baseline.md`) left the other rows' width to Track C.
  - **The judge's endpoint.** D-041 routes the judge, Inkling Small, to its one provider, DeepInfra, at fp8. The routing refuses fp4 builds "so reruns land on comparable weights" (`llm/models.py`). On Nov 17 every trial call returned 404. OpenRouter's endpoint list showed DeepInfra serving the model at fp4 only, at the same price ($0.45/M in, $1.20/M out).

## Decision
1. **The extraction model is `extraction_fast`** (free Nemotron 3.5 Lightning) for B1 and PolicyLens. They freeze on it, so B1 against PolicyLens compares architectures, not models (`docs/specs/pipeline.md`).
2. **Each F2 row runs at its own context width.**
   - **Deep** stays at 0: it was trained there, and it would gate the pipeline there.
   - **The judge** uses one sentence either side (`support.F2_NEIGHBORS`), the card's default.
   - **The baseline** chooses 0 or 1 in its validation trials, since card F2's grid for it includes width.
   - **The classical model** stays at 0, as deep does. It trains and is selected on F2/deep's pairs, so the two rows differ in the model only. Card F2, field 5 also fixes its 12 trials as C × class weight × n-grams, with no width, and gives every row 12. Corrected Nov 17 after Track B's question: the first text said the classical model chose 0 or 1 in its trials.
3. **The judge may use fp4,** and only the judge: `ROUTING[JUDGE]["quantizations"]` gains `fp4`. The generator keeps its floor.
   - Its price ceiling is unchanged.
   - Every F2 judge run, trials and checks alike, is then the fp4 build.
   - Each cached response already stores the provider that answered.

## Alternatives considered
- **Another extraction model at the freeze** (paid Nemotron 3 Super, or the free Super candidate). Every recording and logged run would have to be made again, with new spend and new rate-limit exposure, on the freeze day. Card F3's comparison is meant to be about architecture.
- **±1 for every F2 row, as field 5 reads.** It would measure the deep row at a width it never trained on, and choose F3's verifier at a width F3 doesn't run. It also contradicts field 5's own baseline grid.
- **Keep fp8 and leave F2/foundation unfrozen.** Round 2b opens only when all 11 rows are frozen (D-042), and no fp8 endpoint exists. Freezing the 12 prompt versions without running their choice was the other option. Track C preferred a full row today.

## Consequences
- **Disclosed in card F2's write-up:**
  - the rows don't share one context width, which departs from field 5's "same context";
  - the judge row is the fp4 build, not D-041's fp8.

  Nothing was measured on fp8 judge output before today, so no logged number moves.
- **`llm/models.py` changes,** and F1/llm_draft (Track A, PR #46) froze it. That row is re-frozen with the new hash. The change touches only the judge's routing, which the LLM drafting row doesn't use.
- **D-017's "for now" becomes the setting for the comparison.** A later model change re-freezes F3/b1 and F3/policylens. It needs new recordings and is disclosed.
- **The signed specification names another model.** Appendix A §2 says "NVIDIA Nemotron 3 Super extracts quotes", and a decision record can't change the signed specification. Read 1's pre-registration (`evals/preregistration/read-1.md`) leaves the choice to D-017's follow-up, which this record is, before read 2's pre-registration merges, "with a signed amendment if F2 changes". So decision 1 needs Amendment 3 (Contract Clause 6), raised by Track A on Nov 17 and signed by all three, before read 2's pre-registration. The rows freeze on Lightning in the meantime. If the amendment isn't signed, the model change above follows instead.
