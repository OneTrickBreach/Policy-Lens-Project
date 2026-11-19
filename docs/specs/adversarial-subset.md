# The adversarial fragmented-care subset (B10.1)

**Status (Nov 18):** 37 copies built, by code, from 17 dev-test sources (D-059). Their gold labels are out of scope here: people write them (`data/gold/adversarial_dev.jsonl`, `docs/specs/pt-missing-copies.md`, "Gold labels"). T3b waits on Track A (below).

PLAN.md §9.4's adversarial pool: about 40 dev cases "derived from dev cases with documentation removed". Each copy removes one part of a fragmented chart, so the record a reviewer needs isn't there. The system has to ask for that record, and only that one. The "doesn't over-ask" copies check the other side: when the chart still documents the leaf, the system must not ask.

## The transforms

| | Transform | What is removed | Silver's reading of the copy | Sources | Copies |
|---|---|---|---|---|---|
| T1 | `pt-missing-v1` | Conservative care, from the record and every note (`pt-missing-copies.md`) | `INSUFFICIENT_DOCUMENTATION`, missing the conservative-care leaf | conservative path | 9 |
| T2 | `imaging-missing-v1` | Outside prior imaging: the order's imaging line, and every note sentence about prior imaging | `INSUFFICIENT_DOCUMENTATION`, missing only `C12.first_lumbar_mri` | either path | 17 |
| T3 | `question-missing-v1` | The referring clinician's record: the order's clinical question, and every note sentence of the plan that waits on the MRI | `INSUFFICIENT_DOCUMENTATION`, missing only `C10.treatment_change` | red-flag path | 8 |
| T3, over-ask | `question-kept-v1` | Those note sentences only; the order's question stays | `AUTO_APPROVE` | red-flag path | 3 |
| T2, over-ask | none | none | none | none | **0** |

- **No T2 over-ask copy exists.** None of the 19 eligible sources has a note sentence that matches the generator's prior-imaging cue (`order.IMG_CUE`). With only note sentences removed, the copy would equal its source. Every source's notes do name imaging, in one or two sentences, but about the MRI being requested, not prior imaging. Widening the cue would strip C10's evidence, so the cue isn't widened.
- **T3 uses red-flag-path sources only.** On the conservative path C10 isn't on the satisfying path, so removing it leaves the case approvable: 9 of 9 sources in a dry run. T3b (below) is the proposed variant for that path.

## Which sources

Every source is a **dev-test** gold or silver case (card F3's gate uses copies of dev-test cases). It is never a train, validation or holdout case. Read from its generation record:
- **Common:** no contradiction, and **no vague duration**. A vague-duration source already reads `INSUFFICIENT_DOCUMENTATION` in silver under D-054's routing, so a copy can't change it. T1 now skips them too: its 3 failing copies of Nov 1 are dropped, and 2 sources that pass take their place.
- **T1:** `pt_missing.eligible()`, unchanged apart from the vague-duration skip.
- **T2:** IMG `MET`, from the order's one line, on T1's conservative path or on the red-flag path.
- **T3 and its over-ask copy:** the red-flag path. RF, ORD, IMG and PURPOSE are `MET`, and PURPOSE comes from the order's one line.
- **The draw:** gold first, then silver. Within a pool the order is a seeded hash of the case ID, and the seed is the transform's name (T1 keeps `pt-missing-v1`). Every eligible source is copied.

| Transform | Eligible (gold / silver) | Copies | Dropped, counted |
|---|---|---|---|
| T1 | 9 (6 / 3) | 9 | none |
| T2 | 19 (10 / 9) | 17 | 2 failed the silver check |
| T3 | 10 (4 / 6) | 8 | 2 failed the silver check |
| T3, over-ask | 10 (4 / 6) | 3 | 6 refused (no note sentence to remove); 1 failed the silver check |

- **All 5 silver-check failures come from the same 2 red-flag-path sources.** Neither has an `AUTO_APPROVE` silver reading: one reads `ESCALATE`, the other `INSUFFICIENT_DOCUMENTATION`. (The first has no note sentence, so the over-ask tool refuses it before the check.)
- **No over-ask source was refused** for a sentence that holds another planted span. Seventeen sources give the 37 copies: 14 sources give two copies each, and 3 give three. Each copy has its own opaque case ID, and the datasheet discloses the reuse.

## What the copy removes (no model call)

- **The order's line.** The order note is written by code from fields (`data/notes/order.py`). IMG and PURPOSE each have one field, and the planted span is exactly that field. The copy cuts the field, with its separator: its own line in a form order, one joining space in a prose order.
- **Note sentences.** These use `pt_missing`'s sentence splitter, and the generator's own cues decide what goes: `IMG_CUE` (prior, previous, earlier or last imaging, "no prior imaging", an MRI with a past year) and `PURPOSE_CUE` (an MRI "to evaluate", "pending the MRI", "MRI results"). The cues are the generator's, versioned with it (`lexicon_version` 1).
- **Nothing that stays is touched.** A cut that overlaps any planted span the copy keeps refuses the source. This is the over-ask rule, and it isn't relaxed.
- **Nothing removed survives.** After the cut, no note may match the transform's cue, except the order in an over-ask copy. For T2, the rendered record may not show a prior lumbar MRI.
- **The rendered record** is re-rendered unchanged, under the copy's ID.

## The copy as a case

As in `pt-missing-copies.md`:
- **IDs and pool:** an opaque `case_id` (salted with the transform), the same `patient_id`, `pool = "adversarial"` and `split = "dev"`. The copy stays in its source's partition.
- **Documents:** every document is rebuilt with `Document.build`.
- **Spans:** every planted span the copy keeps is moved by the exact length of the cuts before it, and checked verbatim. Every copy's manifest passes `check_manifest` and silver's status rules before anything is written.
- **Statuses:** the removed concept becomes `NOT_DOCUMENTED` with nothing planted, and the record's `order_omitted` names it. An over-ask copy changes no status. Every other status equals the source's.
- **Provenance stays out of the case.** The side file `data/manifests/pt_missing_sources.jsonl` holds one row per copy: source, source pool, `transform`, lexicon version, partition, seed and draw rank. Its name is kept so every reader of it still works. No system under test is given it.

## The command

```bash
uv run python -m policylens.data.adversarial --tree data/criteria/criteria_tree.v1.json \
    --concept-map data/manifests/concept_map.v1.json --red-flags data/criteria/red_flags.v1.json
```

- **Input:** dev-test cases and generation records only. Bundles are opened only for the drawn sources' patients.
- **The stand-in check.** Silver reads every leaf until the sources have gold labels. The source must derive `AUTO_APPROVE`. The copy must derive the transform's outcome with exactly its missing list.
- **Output:** it rewrites the pool's three files in full, sorted by copy ID:
  - `data/cases/dev/adversarial.jsonl`;
  - `data/manifests/concept/adversarial.jsonl`;
  - the side file.

  It prints counts, never case text. A rerun is byte-identical.
- **Nov 18 run** (tree v1, `concept_map.v1.json`, D-054's routing at main `f0bb24c`):
  - the counts above, with 0 model calls;
  - the 7 T1 copies kept from Nov 1 are byte-identical;
  - only the command's counts, and hashes and IDs, were read. **Nobody reads a copy** until the gold labeling.

## T3b: C15 on the conservative path (prepared, not built)

**The question to Track A:** may a conservative-path copy remove C15's evidence (`C15.aggressive_treatment`, concept TX) instead of C10's?

**The dry run** (silver's statuses only, no copy made):
- **Where C15's evidence sits** on the 9 conservative-path sources: one supporting note sentence in the PCP visit, and one rendered `Procedure` line (the surgery or injection referral; 5 surgery, 4 injection).
- **With C15 `NOT_DOCUMENTED`,** silver still reads all 9 as `AUTO_APPROVE`. C15 `NOT_DOCUMENTED` doesn't block that path, so T3b's copies would fail the check that they become a records request, on every source.
- **With C15 `NOT_MET`,** 6 sources escalate, and 3 ask for C4's records.

So T3b as framed gives no copy. It would need a ruling on how C15's silence should read, which is a rubric matter, not a copy-tool one. If Track A rules, T3b would remove the referral `Procedure` from the record and the note sentence. It would follow T2's mechanics and the same checks.

## Tests (`tests/data/test_adversarial.py`, fixture cases only)

- T2 removes the order's line and its one joining space, and nothing else. Every other span is re-found verbatim.
- T3 removes the question and the plan's MRI sentences.
- The over-ask copy keeps the order byte-identical and changes no status. It is refused when no note sentence matches, or when the sentence holds another planted span.
- Eligibility by transform: T3 never takes a conservative-path source, and no transform takes validation, spare, vague-duration or contradiction sources.
- Exact cuts: in a form order, in a prose order, and in a note, with offsets shifted.
- One patient gives four copies with four IDs, and none of them leaks provenance.
- Determinism, and silver's check (it names the wrong outcome and the wrong missing list).
- Drops are counted, and draw ranks recorded.
- The pool files are sorted, byte-identical on a rerun, and never hold two copies with one ID.
- The command names dev-test paths only.
