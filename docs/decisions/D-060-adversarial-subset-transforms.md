# D-060: The adversarial subset's transforms: T1 without vague durations, T2 (prior imaging) and T3 (clinical question, with the V4 plan sentence on the conservative path), with "doesn't over-ask" copies for T3 only

- **Status:** Accepted (Nov 18) by Track B, as asked by the team. Decision 3 was revised on Nov 19 by Track A's ruling, before the record merged and before any result. Track C approved it in B10.1's PR (#64, Nov 19).
- **Date:** 2026-11-18
- **Decided by:** Track B

## Context
- **PLAN.md §9.4** asks for about 40 adversarial dev cases, "derived from dev cases with documentation removed". Only T1, the 10 PT-missing copies of Nov 1, existed.
- **3 of the 10 T1 copies fail under D-054's routing.** All three have a vague-duration source, which silver already reads as `INSUFFICIENT_DOCUMENTATION`, so removing conservative care changes nothing.
- **The order note is written by code** (`data/notes/order.py`). Its imaging line (C12) and clinical question (C10) are each one field. The generator's cues (`IMG_CUE`, `PURPOSE_CUE`) tell which note sentences say the same.

## Decision
1. **T1** skips vague-duration sources: 9 copies (7 kept byte-identical, 2 new).
2. **T2** (`imaging-missing-v1`) removes the order's imaging line and every `IMG_CUE` note sentence, so C12 becomes `NOT_DOCUMENTED`. It has 17 copies, on either path.
3. **T3** (`question-missing-v1`) removes the order's question and every `PURPOSE_CUE` note sentence, so C10 becomes `NOT_DOCUMENTED`. On the conservative path it also removes silver's V4 plan sentence, the visit note's plan sentence that is C10's evidence there (D-044) and part of the referring clinician's record (Track A, Nov 19). That gives 13 copies: 8 on the red-flag path, and the 5 conservative-path copies that keep C15. The 4 that would lose C15 too are dropped and counted, since a C10 + C15 request tests two leaves.
4. **"Doesn't over-ask" copies:**
   - **T3 has 3** (`question-kept-v1`): the note sentences go, the order's question stays, and the case still approves.
   - **T2 has none.** No source has an `IMG_CUE` note sentence, and the cue isn't widened.
   - **The over-ask rule isn't relaxed:** a cut that touches any other planted span refuses the source.
5. **Same rules as T1:** no model call and dev-test sources only. Every kept span is re-found and `check_manifest` passes. Reruns are byte-identical. A failing copy is dropped and counted, never edited by hand. The output is counts only, and nobody reads a copy before its gold labeling.

## Alternatives considered
- **Keep the 3 vague-duration T1 copies.** Their expected outcome would be wrong: their source is already a records request.
- **Widen `IMG_CUE` to every imaging sentence,** to make T2 over-ask copies. Those sentences are about the MRI being requested, which is C10's evidence, so the copy would remove the wrong leaf.
- **T3 on the conservative path without the plan sentence** (Nov 18's version). The copy still approves (9 of 9), because silver's V4 rule settles C10 with the plan sentence. That came from the copies' silver statuses, not a pipeline run; the Nov 19 fix corrects the construction before any result.
- **T3b, removing C15's evidence instead.** Silver's C15 rule cites the order's treatment question, so C15 isn't silent while that question stays. T3b would give no copy.
- **One copy per source.** That gives far fewer than 40 copies: only 17 dev-test sources are approvable at all. Reuse is disclosed instead.

## Consequences
- **The pool is 42 copies from 17 sources:** 9 sources give two copies each, and 8 give three. That's disclosed in the datasheet. Results on the pool are reported per transform.
- **The copies' gold labels** (`data/gold/adversarial_dev.jsonl`) are written by people. They are out of this change.
- **`pt_missing.py` loses its command.** `policylens.data.adversarial` writes the pool's three files. The side file keeps its name, `pt_missing_sources.jsonl`, and now holds every transform's rows.
- **The data version** is rewritten for the three files.
- **Spec:** `docs/specs/adversarial-subset.md`.
- **Nov 21 note (after labeling):** by the plan's rule, fixed before labeling, a copy whose gold-derived outcome isn't its transform's expected outcome is dropped and counted, not fixed.
  - **7 of the 42 are dropped:** 3 copies whose source's own gold doesn't approve; 2 sent to a nurse by a doubtful red flag (D-021); 2 asking for more than the removed leaf.
  - **The scored pool is 35:** T1 8, T2 15, T3 10, over-ask 2.
  - **Where it's recorded:** the list is `data/gold/adversarial_dropped.json`, and the labels stay in `adversarial_dev.jsonl`.
