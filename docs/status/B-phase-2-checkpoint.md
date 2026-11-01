# Track B Phase 2 checkpoint (draft)

**Draft, opened Oct 31.** The checkpoint review (the full review, with an independent reviewer) runs after the holdout hashes are committed. This file holds its known gaps until then. Phase 2 then goes to `main` in one PR from `track-b`, covering Phases 0 to 2.

## Known gaps

### G1: Code-written chart lines are read by a keyword baseline almost as well as by silver

**Found by Track C (Oct 31).** B0 v0, tuned on validation, nearly matches silver there. The lines code writes into every chart come from small, fixed phrase sets, and a regex reads them.

**How much rests on them.** On the 200 silver dev cases, 913 of the 1,447 `MET`/`NOT_MET` silver labels (63%) are settled only by code-written text, with no note text among their `ENTAILED` spans:

| Leaf | Settled only by code-written text | Which line |
|---|---|---|
| C8 | 200 of 200 | the order's signature (and NM-ORD wordings) |
| C10 | 191 of 191 | the order's clinical question |
| C12 | 178 of 178 | the order's prior-imaging line, and the record's MRI procedure line |
| C4, C5, C6 | 91 each | the order's red-flag screen line (3 wordings) |
| C15 | 36 of 187 | the clinical question |
| C2 | 30 of 189 | the rendered PT summary line |
| C9 | 5 of 180 | the coded condition (record) |

**How the table is computed** (asked by Track C, Oct 31). It was computed on the silver dev labels before the G1 rebuild:
- **Field used.** Each evidence span's `span.document_id` is looked up in the case's `documents`. The document's `source` and `kind` fields decide its class:
  - `source == "imaging_order"`: code-written (the order);
  - `kind == "fhir_resource"`: code-written (the rendered record);
  - any other document, which is a `kind == "note"` document from the generator: note text.
- **Which spans count.** Only evidence with `support == "ENTAILED"`. A `NOT_ENTAILED` span never settles a label.
- **Which labels count.** Only labels with `status` `MET` or `NOT_MET`.
- **The rule.** A label is "settled only by code-written text" when it has at least one `ENTAILED` span and none of them is in a note.
- **One edge case.** A settled label with no `ENTAILED` span would count on the note side, but silver has none: every settled silver label cites one.
- **Ready for the B0 report.** The same split comes from the case files alone, with no manifest, so the B0 report can use it on gold labels.

**What the wording looks like now:**
- **Field labels never vary:** "Clinical question:", "Prior lumbar imaging:", "Ordered by:".
- **Some values have one wording only.** The `MET` prior-imaging line is always "Prior lumbar imaging: none."
- **The clinical question's phrase set tracks its plan.** "surgical planning"/"injection planning" appear exactly when TX is `MET`.
- **The screen line** has 3 wordings, and all of them say "red flag".
- **The PT summary** is one canonical rendering, by design (D-015).

**Approved by Track C (Oct 31), with four conditions:**
1. Each value's wordings are written as one list, then dealt with a seed into bank A (train, validation) and bank B (dev-test, holdout). Both get the same layout mix (form or prose, field order) and the same rates. Only wordings a real order form would use; nothing written to dodge a regex.
2. Every system tunes on bank A only.
3. Track C asked which field the table above uses (answered above).
4. The PT summary stays canonical, and the screen line is dropped.

**Built on Oct 31 (D-034; `docs/specs/imaging-order.md`).**
- **The banks.** Every code-written order line draws from its partition's bank: header, study, indication, ordering provider, clinical-question label and value, prior imaging and signature (NM-ORD ones too). There are 3–4 wordings per value per bank, and the field labels vary ("Reason for exam:", "Question for radiology:", ...).
- **Layout.** Each order is a fielded form, or one prose paragraph (30%). The fields come in one of 4 orders. The draws don't depend on the bank.
- **Screen line.** Dropped.
- **PT summary.** Unchanged (D-015).
- **The rebuild checks.** It refuses to write if any other document, span outside the order or status changes, or if a span fails stage 1.
- **Tests:** 32 order tests. Among them: bank disjointness and the seeded deal, no other-bank wording in any partition, the same layouts, omissions and statuses in both banks, the prose rate, and the holdout command's refusals, backup, counts-only output and paths.

**Dev rebuilt (Oct 31, 0 model calls).**
- **Result.** 280 orders rebuilt: 43 with an omitted line, 78 in prose.
- **Checked against the files before it:**
  - every note and record document, every status and every omission is identical;
  - the 130 `RF-screen` spans are gone;
  - no dev-test order carries a bank-A wording.
- **B0 v0's order patterns now miss dev-test.** Its `Clinical question:` pattern matches 0 dev-test orders, down from 76 of 80. Its `Prior lumbar imaging: none` pattern matches 17, down from 66.
- **Silver dev is stale until G3.** `data/gold/silver_dev.jsonl` and the silver manifests (`data/manifests/{train,validation,dev-test}.jsonl`) still cite the old order documents: 1,034 of the 2,000 labels name a document that no longer exists. They are rewritten on tree v1, after Track A's freeze, and nothing should read them before then.

**The holdout rebuild (person-run, ready).** `POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.order --partition holdout`, in the person's own terminal:
- it refuses inside Claude Code or without the offline flag;
- it runs the dev checks;
- it backs up both holdout files to `<name>.pre-g1` inside the guarded directory;
- it prints counts only.

G3's holdout record spans (Q9) come in a second, later run of the same command, once G3 is built.

**What it changes.** The order document's text and span offsets, and the screen line's removal. Notes, records and every other span stay byte-identical, and every generation-record status stays the same. Silver's red-flag leaves in the 94 cases that carried the screen line are settled by note text under rubric v1's Q4 (G3).

**Cost.** $0 and 0 model calls.

### G3: Silver under rubric v1 (A7.1)

**Status:** Track B accepted three push-backs on Track A's rubric draft (`data/criteria/rubric.v1.md` on `track-a`), and they are with Track A.
- **Track C agrees** with the C9 and C2 push-backs (Oct 31).
- **On Q13, Track C proposed a change, and Track B agrees** (below).
- Nothing is built until Track A confirms them and freezes tree v1.

**The push-backs:**
1. **C9:** a clinician's symptom history and a coded diagnosis aren't findings. An exam finding, a clinician-stated finding or a coded finding (a deficit) is. Otherwise C9 can never be `NOT_DOCUMENTED`, and 10 silver dev cases flip from a records request to approval.
2. **C2:** a quote that the patient has tried no conservative care is `NOT_MET`.
3. **Q13** *(revised Oct 31, on Track C's proposal):*
   - Patient interest the physician only records doesn't settle C15. It is quoted `SUPPORTS`/`NOT_ENTAILED`.
   - So C15 is `NOT_DOCUMENTED` unless something else settles it. A recorded decline still makes C15 `NOT_MET`.
   - The earlier push-back made it `NEEDS_JUDGMENT` when nothing else settles C15.
   - **No silver dev label changes.** All 10 silver dev cases with the patient-interest template (NM-TX-01) already quote the line `SUPPORTS`/`NOT_ENTAILED`, and something else settles C15 in every one: a refuting TX span in 5, a red flag in 5.

**What changes, if they are accepted** (0 model calls, everything rebuilt from the cache):

| Rule | Change | Silver dev labels |
|---|---|---|
| Q4 | Any red-flag denial refutes every group without its own flag | 90 `NOT_DOCUMENTED` → `NOT_MET` |
| Q9 | C2 `NOT_MET` for symptoms under 4 weeks, citing the rendered "Onset:" line. The generator gains that record span | 69 keep `NOT_MET`, with a new citation |
| C2 | Care under 4 weeks with longer symptoms: the PT summary is `REFUTES`/`NOT_ENTAILED` | 8 `NOT_MET` → `NOT_DOCUMENTED` |
| Q15 | Decision 6's gap rule is undone. Nothing is cited for the presumed half, and a red flag counts as another purpose | 6 (2 → `NOT_MET`, 4 → `MET`); 40 labels drop the clinical-question citation |
| C9, Q13, Q16 | none | 0 |

- **In all, 104 of 2,000 labels change.** The silver mix goes from 66/67/67 to 66 approve, 76 escalate and 58 records requests.
- **Rubric v1 as drafted** would instead change 133 labels and give 76/75/49.

**Rebuilt with G1.** The holdout's Q9 record spans come from the same person-run holdout rebuild as G1. Silver for the holdout uses tree v1 and `concept_map.v1.json`.

### G2: Track C is partly unblinded on validation (D-033)

This is disclosed in `docs/datasheet.md`. The B7.2 report runs with `--unblinded <Track C's handle>`.

**Resolved (Oct 31):** at Track C's request, the batch plan (`data/splits/labeling_batches.v1.json`) deals the validation singles to the two blind labelers only:
- the 30 shared validation cases go to all three;
- each blind labeler gets 5 validation and 5 dev-test singles;
- Track C gets 10 dev-test singles.

The sheets are exported once tree v1 is frozen, because labels name tree v1's leaves.

## Order of the remaining Phase 2 steps

1. **Done (Oct 31):** G1 built, and dev rebuilt from the committed files.
2. **Waiting:** Track A's answer on the push-backs (with the revised Q13), and tree v1's freeze (G3).
3. **Track B builds** G3, then rewrites silver dev on tree v1. That fixes silver's stale order citations.
4. **A person rebuilds the holdout** from the committed files, outside Claude Code, with `order --partition holdout`:
   - G1 can run now;
   - G3's record spans need a second run once G3 is built.

   The holdout's 240 cases were generated on Oct 31.
5. **The PT-missing copies** are made from the rebuilt dev-test (B10.1).
6. **Holdout silver labels and `hash-holdout`** follow, and the hashes are committed. Both `.gitignore` rules are in.
7. **The checkpoint review** fills in this file.
8. **One PR from `track-b` to `main`** for Phases 0 to 2, so Track C can score.
