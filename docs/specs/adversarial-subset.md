# The adversarial fragmented-care subset (B10.1)

**Status (Nov 22):** 42 copies built, by code, from 17 dev-test sources (D-060), and labeled by people (420 labels, one labeler per copy). **35 are scored**: 7 whose gold-derived outcome isn't their transform's expected one are dropped and counted, under the rule fixed before labeling ("The scored pool", below).

PLAN.md §9.4's adversarial pool: about 40 dev cases "derived from dev cases with documentation removed". Each copy removes one part of a fragmented chart, so the record a reviewer needs isn't there. The system has to ask for that record, and only that one. The "doesn't over-ask" copies check the other side: when the chart still documents the leaf, the system must not ask.

## The transforms

| | Transform | What is removed | Silver's reading of the copy | Sources | Copies |
|---|---|---|---|---|---|
| T1 | `pt-missing-v1` | Conservative care, from the record and every note (`pt-missing-copies.md`) | `INSUFFICIENT_DOCUMENTATION`, missing the conservative-care leaf | conservative path | 9 |
| T2 | `imaging-missing-v1` | Outside prior imaging: the order's imaging line, and every note sentence about prior imaging | `INSUFFICIENT_DOCUMENTATION`, missing only `C12.first_lumbar_mri` | either path | 17 |
| T3 | `question-missing-v1` | The referring clinician's record: the order's clinical question, every note sentence of the plan that waits on the MRI, and the sentence of silver's V4 plan span | `INSUFFICIENT_DOCUMENTATION`, missing only `C10.treatment_change` | either path | 13 |
| T3, over-ask | `question-kept-v1` | Those note sentences only; the order's question stays | `AUTO_APPROVE` | red-flag path | 3 |
| T2, over-ask | none | none | none | none | **0** |

- **No T2 over-ask copy exists.** None of the 19 eligible sources has a note sentence that matches the generator's prior-imaging cue (`order.IMG_CUE`). With only note sentences removed, the copy would equal its source. Every source's notes do name imaging, in one or two sentences, but about the MRI being requested, not prior imaging. Widening the cue would strip C10's evidence, so the cue isn't widened.
- **T3 on the conservative path** also removes silver's V4 plan sentence (Track A, Nov 19; below). The over-ask copy stays on the red-flag path.

## Which sources

Every source is a **dev-test** gold or silver case (card F3's gate uses copies of dev-test cases). It is never a train, validation or holdout case. Read from its generation record:
- **Common:** no contradiction, and **no vague duration**. A vague-duration source already reads `INSUFFICIENT_DOCUMENTATION` in silver under D-054's routing, so a copy can't change it. T1 now skips them too: its 3 failing copies of Nov 1 are dropped, and 2 sources that pass take their place.
- **T1:** `pt_missing.eligible()`, unchanged apart from the vague-duration skip.
- **T2:** IMG `MET`, from the order's one line, on T1's conservative path or on the red-flag path.
- **T3:** PURPOSE `MET`, from the order's one line, on T1's conservative path or on the red-flag path (RF, ORD, IMG and PURPOSE `MET`).
- **T3's over-ask copy:** the red-flag path only.
- **The draw:** gold first, then silver. Within a pool the order is a seeded hash of the case ID, and the seed is the transform's name (T1 keeps `pt-missing-v1`). Every eligible source is copied.

| Transform | Eligible (gold / silver) | Copies | Dropped, counted |
|---|---|---|---|
| T1 | 9 (6 / 3) | 9 | none |
| T2 | 19 (10 / 9) | 17 | 2 failed the silver check |
| T3 | 19 (10 / 9) | 13 | 6 failed the silver check |
| T3, over-ask | 10 (4 / 6) | 3 | 6 refused (no note sentence to remove); 1 failed the silver check |

- **5 of the silver-check failures come from the same 2 red-flag-path sources.** Neither has an `AUTO_APPROVE` silver reading: one reads `ESCALATE`, the other `INSUFFICIENT_DOCUMENTATION`. (The first has no note sentence, so the over-ask tool refuses it before the check.)
- **The other 4 are conservative-path T3 copies that lose C15 with the plan sentence.** Their only other C15 evidence is a referral line naming no surgery or injection, which settles nothing (silver's V1). So silver reads them as missing C10 and C15. A request for both would be right for them, but it tests two leaves, so it isn't T3. They're dropped and counted (Track A, Nov 19).
- **No over-ask source was refused** for a sentence that holds another planted span. Seventeen sources give the 42 copies: 9 sources give two copies each, and 8 give three. Each copy has its own opaque case ID, and the datasheet discloses the reuse.

## What the copy removes (no model call)

- **The order's line.** The order note is written by code from fields (`data/notes/order.py`). IMG and PURPOSE each have one field, and the planted span is exactly that field. The copy cuts the field, with its separator: its own line in a form order, one joining space in a prose order.
- **T3's V4 plan sentence.** On the conservative path, silver settles C10 with the visit note's plan sentence when the order has no question (V4, D-044). That's a supporting TX span in a note, not the order, whose quote matches `silver.MRI_WAIT`. T3 cuts the sentence holding it, and drops that span from the copy. It is part of the referring clinician's record (Track A, Nov 19). The red-flag-path sources have no such span (TX is `NOT_DOCUMENTED` there), so their 8 copies are byte-identical to Nov 18's.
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
- **Nov 19 run** (main `c71705f`, 11/11 rows frozen), after Track A's T3 ruling:
  - the counts above, with 0 model calls;
  - the 37 copies of Nov 18 are byte-identical, and 5 conservative-path T3 copies are new;
  - only counts, hashes and IDs were read.

## T3 on the conservative path (Track A, Nov 19)

- **Tree v1 puts C10 on every path:** the root is C1 AND C7 AND C11, and C7 is C8 AND C9 AND C10.
- **Correction (Nov 19).** The Nov 18 finding that "removing C10 leaves the case approvable, 9 of 9" came from the copies' silver statuses, not a pipeline run. It removed only PURPOSE's spans, while silver's V4 rule still settled C10 with the visit note's plan sentence. This fixes the copies' construction before any result was computed on them.
- **What silver cites on the 9 conservative-path sources** (counts and line kinds only):
  - **C10:** the order's question and the visit note's plan sentence (TX-planted), on all 9.
  - **C15, 5 sources:** a coded `Procedure` line naming surgery or injection, the order's question, and the plan sentence.
  - **C15, 4 sources:** the order's question and the plan sentence. A referral-code-only line is left unsettled.
- **Track A's ruling:** T3 also removes the V4 plan sentence there. It is C10's evidence (D-044) and part of the referring clinician's record. The 5 copies that keep C15 through their surgery or injection line are T3; the 4 that would lose C15 are dropped and counted.
- **T3b** (removing C15's evidence instead) isn't built. While the order's question names the treatment decision, silver's C15 rule cites it, so C15 is never silent there.

## Labeling the copies (`batches --round adversarial`, Nov 19)

The copies' gold labels come from people (D-007). They go to `data/gold/adversarial_dev.jsonl`, never `dev.jsonl`, through the batch flow every round uses: export, seal, post the hash, collect.

- **The plan** (`data/splits/labeling_batches.v1.adversarial.json`, written by `batches plan-adversarial` from `ADVERSARIAL_SPLIT`):
  - a gold source's copies (pre-filled) go to one person;
  - a silver source's copies (blank) go at most one per person (Nov 21), so nobody reads two copies of one chart and labels the second from memory of the first. They're dealt to different people in case-ID order (a tuple in `ADVERSARIAL_SPLIT`);
  - **one exception, disclosed:** deva had labeled her 5 blank copies (sources `lbp-8b5b68d433`, 3 copies, and `lbp-a72917d90a`, 2) before the re-deal, so they stay with her (`ADVERSARIAL_READ_TOGETHER`). Those 5 were read by one labeler who saw the sibling copies;
  - a gold source's copies go to someone other than its single labeler in round 1 or 2b, so the confirmation is a second reading. A round-2b shared source was labeled by all three, so anyone may confirm it;
  - **one labeler per copy, so no κ on this pool.**

  | Person | Silver sources: blank | Gold sources: pre-filled | Copies |
  |---|---|---|---|
  | deva | 6 | 9 | 15 |
  | teja | 5 | 9 | 14 |
  | ishan | 5 | 8 | 13 |

  The re-deal (Nov 21) moved the 11 unlabeled silver-source copies. A source with 3 copies needs 3 people, so deva takes one copy of `lbp-5675f5f73e`, and each 2-copy source goes one copy to teja and one to ishan. The pre-filled assignments didn't change. That's as balanced as the rule allows without moving gold-source copies.

- **A silver source's copy gets a blank sheet,** labeled in full like round 2b's. Nothing on it says which transform made the copy, so the labeler finds what's missing from the chart.
- **A gold source's copy gets a pre-filled sheet** (`labels/prefill.py`) to confirm or correct:
  - it starts from the source's resolved gold (`derive.resolve` on `dev.jsonl`);
  - every gold span is moved to its place in the copy: a note's by the copy's exact cuts, a rendered line's at the same offsets, since the copy renders the same resource unchanged. Every moved span is checked verbatim;
  - the removed leaf is `NOT_DOCUMENTED`, with no evidence;
  - a leaf whose gold span fell in removed text keeps its other spans but no status. The person decides it again, and the sheet can't be imported until they do. `<copy>.prefill.md` beside the sheet lists those leaves;
  - an over-ask copy removes no leaf, so every status is kept;
  - each copy is rebuilt from its source by its transform first, and must equal the committed copy byte for byte, so the cuts used are the ones that made it;
  - the label's annotator is the confirmer, and its note says `derived from <source> by <transform>`.
- **When each opens:**
  - the blank sheets open now (the round opens after the row freeze, which is complete);
  - the pre-filled sheets open after **round 2b's collect**, because round 2b relabels C2, C10 and C15 on the round-1 sources and labels the other gold sources in full. Until then `export` writes the blank sheets and says the pre-filled ones wait.
- **Anchoring.** A pre-filled sheet anchors its confirmer on the source's labels. The PT-missing spec accepted that for gold sources; the datasheet names it.
- **Checked on the real copies** (counts only, no text read): all 26 pre-filled copies rebuild byte-identical. The round-1 sources' current gold spans move onto their copies, except those in removed text.

## The scored pool (Nov 21, `labels/adversarial_pool.py`)

**The rule, fixed with the plan before labeling:** a copy whose gold-derived outcome isn't its transform's expected outcome is dropped from the scored pool and counted, never fixed. Expected means:
- a records request missing exactly the removed leaf, for T1, T2 and T3;
- `AUTO_APPROVE`, for an over-ask copy.

The outcome is derived the way the runner derives it (`derive.gold_statuses`, then `decide.status_outcome`). The dropped copies' labels stay in `data/gold/adversarial_dev.jsonl`.

| Transform | Copies | Scored | Dropped |
|---|---|---|---|
| T1 `pt-missing-v1` | 9 | 8 | 1 |
| T2 `imaging-missing-v1` | 17 | 15 | 2 |
| T3 `question-missing-v1` | 13 | 10 | 3 |
| T3 over-ask `question-kept-v1` | 3 | 2 | 1 |
| **All** | **42** | **35** | **7** |

**Why the 7 are off** (classified from the statuses and the source's gold):
- **The source's own settled gold doesn't approve (3):** the copies of gold source `lbp-9ceac969df` (`lbp-24cede8214` T2, `lbp-fa0f7ce2ea` T3, `lbp-e40ea57c66` over-ask). Silver, the stand-in when the copies were made, read it as approvable. Each copy differs from the source's gold only in its removed leaf, so the copies escalate as their source does.
- **A doubtful red flag (2, D-021):** the copies of `lbp-37684294fe` (`lbp-6ac74ae18c` T2, `lbp-f25ecfc98b` T1). The source's gold approves, but has C6 as `NEEDS_JUDGMENT`, so once a leaf is missing the case goes to a nurse, not to a records request.
- **A records request for more than the removed leaf (2):**
  - `lbp-ae058a1f56` (T3): C10 and C15. Track A's Nov 19 ruling says such a copy isn't T3;
  - `lbp-8cf1bffe80` (T3, silver source): C10 and C9.

**The list** is `data/gold/adversarial_dropped.json`. It holds each dropped copy's ID, transform, source, outcome, missing leaves and reason, and the pool that stays, per transform. `python -m policylens.labels.adversarial_pool --write` writes it from the labels, and without `--write` it checks the committed list, as a test does. A run on the adversarial pool leaves those copies out (`adversarial_pool.dropped()`, Track C's runner). Results on the pool are reported per transform on the 35.

## Tests (`tests/data/test_adversarial.py`, fixture cases only)

- T2 removes the order's line and its one joining space, and nothing else. Every other span is re-found verbatim.
- T3 removes the question and the plan's MRI sentences. On the conservative path it also cuts the V4 plan sentence and drops its span; T2 and the over-ask copy never cut it.
- Overlapping cuts are merged, so no character is cut twice.
- The over-ask copy keeps the order byte-identical and changes no status. It is refused when no note sentence matches, or when the sentence holds another planted span.
- Eligibility by transform: the over-ask copy never takes a conservative-path source, and no transform takes validation, spare, vague-duration or contradiction sources.
- Exact cuts: in a form order, in a prose order, and in a note, with offsets shifted.
- One patient gives four copies with four IDs, and none of them leaks provenance.
- Determinism, and silver's check (it names the wrong outcome and the wrong missing list).
- Drops are counted, and draw ranks recorded.
- The pool files are sorted, byte-identical on a rerun, and never hold two copies with one ID.
- The command names dev-test paths only.
