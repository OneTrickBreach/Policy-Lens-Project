# Track B Phase 2 checkpoint

**Opened Oct 31; reviewed Nov 1.** An independent reviewer read the whole `track-b` diff against PLAN.md on Nov 1, after the first holdout run. The verdict, the findings and what was done about each are in "The checkpoint review" below. Phase 2 goes to `main` in one PR from `track-b`, covering Phases 0 to 2.

## What isn't done (stated plainly)

- **B7.2 (agreement) and B7.3 (gold to 60) are not done.** Their "Done when" lines need people's labels. The sheets are exported, and labels come back through the sealed hand-in (`docs/specs/labels-batches.md`). `data/gold/dev.jsonl` doesn't exist yet, and PLAN.md dated it Oct 27, so it is late.
- **B10.1 is in part.** The copies' gold check and Track B's confirmation are scheduled for Week 9, after the singles are labeled. Growing the pool to about 40 is later.
- **B8.1:** the audit tool is built but not run, and gold to 90 is a Phase 3 task.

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
4. The PT summary stays canonical, and the screen line is dropped. *(The screen line came back on Nov 1, banked: see D-036 below.)*

**Built on Oct 31 (D-034; `docs/specs/imaging-order.md`).**
- **The banks.** Every code-written order line draws from its partition's bank: header, study, indication, ordering provider, clinical-question label and value, prior imaging and signature (NM-ORD ones too). There are 3–4 wordings per value per bank, and the field labels vary ("Reason for exam:", "Question for radiology:", ...).
- **Layout.** Each order is a fielded form, or one prose paragraph (30%). The fields come in one of 4 orders. The draws don't depend on the bank.
- **Screen line.** Dropped on Oct 31, and back as a banked red-flag field on Nov 1 (D-036, below).
- **PT summary.** Unchanged (D-015).
- **The rebuild checks.** It refuses to write if any other document, span outside the order or status changes, or if a span fails stage 1.
- **Tests:** 32 order tests. Among them: bank disjointness and the seeded deal, no other-bank wording in any partition, the same layouts, omissions and statuses in both banks, the prose rate, and the holdout command's refusals, backup, counts-only output and paths.

**Dev rebuilt (Oct 31, 0 model calls).**
- **Result.** All 280 dev orders rebuilt. Among the 200 silver cases, 32 have an omitted line and 59 are in prose.
- **Checked against the files before it:**
  - every note and record document, every status and every omission is identical;
  - every `RF-screen` span is gone;
  - no dev-test order carries a bank-A wording.
- **B0 v0's order patterns now miss dev-test.** Its `Clinical question:` pattern matches 0 dev-test orders, down from 76 of 80. Its `Prior lumbar imaging: none` pattern matches 17, down from 66.
- **Silver dev was stale until G3.** From Oct 31 to Nov 1, 1,034 of the 2,000 silver labels cited order documents that no longer existed. G3 rewrote silver on tree v1 on Nov 1, and a test now checks that every committed silver quote is in its case.

**The holdout rebuild (person-run, ready).** `POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.order --partition holdout`, in the person's own terminal:
- it refuses inside Claude Code or without the offline flag;
- it runs the dev checks;
- it backs up both holdout files to `<name>.pre-g1` inside the guarded directory;
- it prints counts only.

G3's holdout record spans (Q9) come in a second, later run of the same command, once G3 is built.

**What it changes.** The order document's text and span offsets. Notes, records and every other span stay byte-identical, and every generation-record status stays the same.

**The red-flag field comes back (D-036, Nov 1).**
- **Why.** Rubric v1's Q4 and Q18 make a screen refute only the leaf whose items it names, or every leaf for a whole-list denial. Track B had read Q4 as "any denial refutes every group", and that reading was wrong. Our notes rarely name trauma, so without the line the silver mix would fall to 66/23/111.
- **Track C's three conditions:**
  - the field is dealt into banks A and B, and varied within each bank, with half its wordings not built on "red flag";
  - it keeps the old carry;
  - it goes only on cases planned with no red flag.

  Track A adds "or the order's red-flag field" to Q18.
- **The dev rebuild (0 model calls).** The field is back on exactly the cases that carried it before G1: 94 of the 200 silver cases. Every check passed again: every note, record document, status and omission is unchanged.

**Cost.** $0 and 0 model calls.

### G3: Silver under rubric v1 (A7.1)

**Status: built (Nov 1).** Tree v1 was frozen (D-035, `tree_sha256` c1bdb2801804…), with rubric v1, which carries all three of Track B's push-backs, Track C's revised Q13 and Track A's C6 answer. Rubric v1 is copied into the labeling guide's §6. `concept_map.v1.json` and the v1 silver rules are built, dev is rebuilt from the committed files (0 model calls), and silver dev is rewritten on v1.

**The push-backs, all in rubric v1:**
1. **C9:** a clinician's symptom history and a coded condition alone aren't findings. An exam finding, a clinician-stated finding or a coded deficit is.
2. **C2:** a quote that the patient has tried no conservative care is `NOT_MET`.
3. **Q13** *(on Track C's proposal):* interest the physician only records is quoted `SUPPORTS`/`NOT_ENTAILED`, so C15 is `NOT_DOCUMENTED` unless something else settles it. No silver dev label changes: in all 10 cases with that template, something else settles C15.

**What rubric v1 changes in silver dev** (0 model calls, everything rebuilt from the committed files):

| Rule | Change | Silver dev labels |
|---|---|---|
| Q4, Q18 | A screen refutes the leaves whose items it names, or every leaf when it denies red flags as a whole, as the order's red-flag field does (D-036). Silver reads the field by its `RF-screen` item | C4 `NOT_MET` 94, `NOT_DOCUMENTED` 104; C5 `NOT_MET` 115; C6 `NOT_MET` 124 |
| C6 (Q8; Track A, Nov 1) | Weakness counts only when bilateral or documented as worsening. A coded weakness with no side, grade or course is a doubtful red flag: `NEEDS_JUDGMENT` (D-021) | 11 `MET` → `NEEDS_JUDGMENT` |
| Q9 | C2 `NOT_MET` for symptoms under 4 weeks, citing the rendered "Onset:" line. The generator gains that record span | 69 keep `NOT_MET`, with a new citation |
| C2 | Care under 4 weeks with longer symptoms: the PT summary is `REFUTES`/`NOT_ENTAILED` | 8 `NOT_MET` → `NOT_DOCUMENTED` |
| Q15 | Decision 6's gap rule is undone. Nothing is cited for the presumed half, and a red flag counts as another purpose | 6 (2 → `NOT_MET`, 4 → `MET`); 40 labels drop the clinical-question citation |
| C9, Q13, Q16, Q19 | none | 0 |

- **The rewrite (Nov 1): 68 of 2,000 labels changed status, and the silver mix went from 66/67/67 to 61 approve, 70 escalate and 69 records requests.**
  - **C6:** 30 `NOT_DOCUMENTED` → `NOT_MET`, and 5 `MET` → `NEEDS_JUDGMENT`. Those 5 are the coded-only neuro-deficit cases that go to the nurse, as Track A intends.
  - **C5:** 21 `NOT_DOCUMENTED` → `NOT_MET`.
  - **C2:** 6 `NOT_MET` → `NOT_DOCUMENTED`.
  - **C15:** 2 → `NOT_MET`, 4 → `MET`.
  - **The Q9 onset citations** keep C2 `NOT_MET` on 78 silver cases. That is 9 more than the Oct 31 count of 69: that count took the earliest back condition in the record, and 11 patients also have an earlier, separate back episode.
  - **Short care, fewer than projected.** Only 6 of the 19 long-symptom short-care cases became `NOT_DOCUMENTED`. The others are planted contradictions, which stay `NEEDS_JUDGMENT`.
- **By partition:** train 34/44/42, validation 14/12/14, dev-test 13/14/13.
- **Superseded projections.** The Nov 1 projection of about 59/61/80 had no exam line (6 of the 11 silver neuro-deficit cases now have one) and counted contradiction cases as short care. The Oct 31 projection (66/76/58) assumed the wrong Q4 reading.

**A code-written exam line for weakness** (Track A's suggestion; decided by Track B on Nov 1; built with G3, D-037, `docs/specs/record-extras.md`).
- **The problem.** C6 under v1 needs weakness documented with side, grade and course. Today a neuro-deficit chart has only the record's coded "Weakness of muscle of lower limb" and the patient's own report in the notes.
- **What is added.** For about 70% of neuro-deficit cases, chosen by a seeded draw, code adds one structured exam result (an Observation) to the rendered record. Its one line states side, grade and course, for example "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit."
  - **Always qualifying.** Each line is worsening or covers both legs. The side is both legs when the notes already say "extremities", "legs" or "both", so the record never contradicts a note.
  - **The rest stay coded-only.** Their C6 stays `NEEDS_JUDGMENT`, so the doubtful red flag that goes to the nurse (D-021) is still tested.
- **Cost and scope.**
  - 0 model calls. The Synthea output isn't changed: code adds the line at rebuild time from the patient's facts and a seed.
  - The renderer gains this one Observation type. Each affected case gets one new record document and one red-flag supporting span.
  - Notes, the order, every other document, span and status are unchanged, and the rebuild checks that.
- **Cases.** Every neuro-deficit case in dev, gold or silver, is eligible; 11 of the 200 silver cases are neuro-deficit. The holdout's get the line from the person-run rebuild, counts only.
- **Confirmed by Track A (Nov 1):** "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit" is C6 `MET`, `SUPPORTS`/`ENTAILED`. Weakness with no course documented stays `NEEDS_JUDGMENT`.
- **Built:** 6 of the 11 silver neuro-deficit cases got the line (3 on one leg, 3 on both). The rebuild checks passed.
- **Silver.** The G3 C6 rule cites the line as settling C6 (`MET`); a coded weakness alone stays `NEEDS_JUDGMENT`.

**Rebuilt with G1.** The holdout's Q9 record spans and the weakness exam lines come from the same person-run holdout rebuild as G1. Silver for the holdout uses tree v1 and `concept_map.v1.json`.

### G2: Track C is partly unblinded on validation (D-033)

This is disclosed in `docs/datasheet.md`. The B7.2 report runs with `--unblinded <Track C's handle>`.

**Resolved (Oct 31):** at Track C's request, the batch plan (`data/splits/labeling_batches.v1.json`) deals the validation singles to the two blind labelers only:
- the 30 shared validation cases go to all three;
- each blind labeler gets 5 validation and 5 dev-test singles;
- Track C gets 10 dev-test singles.

The sheets are exported once tree v1 is frozen, because labels name tree v1's leaves.

## The checkpoint review (Nov 1)

**Verdict: ready with fixes.**
- **Tests:** 1,186 passed, with the live LCD test deselected.
- **Determinism:** the dev rebuild and silver dev were rebuilt in memory from the committed files, byte-identical.
- **The rebuild's safety claim** is enforced.
- **The holdout commands** refuse inside Claude Code.
- **The counts in this file** matched the reviewer's recomputation.

| # | Finding | What was done |
|---|---|---|
| F1 | The sheet import and §3 refused `MET` with a `REFUTES`/`ENTAILED` screen, which rubric v1 asks for when a screen names other items beside a present red flag. Silver quoted such screens `NOT_ENTAILED` | **Fixed.** The import allows it on red-flag leaves only (`sheets.red_flags_for`), §3 says so, and silver quotes the screen `ENTAILED`. **Flagged to Track C:** `eval/derive.py` and `schemas/results.py` have the same `MET` rule |
| F2 | Holdout silver printed case IDs and statuses on a refusal | **Fixed:** `holdout_silver` prints counts only, and is tested on `tmp_path` |
| F3 | C15 cited a doubtful red flag (coded weakness alone) as `ENTAILED` | **Fixed:** C15 is `NEEDS_JUDGMENT` on those 5 silver cases unless a treatment plan settles it. The outcome mix doesn't change: they already escalate |
| F4 | C4 cited a bone-risk line alone as `ENTAILED` | **Fixed:** `SETTLE_WORDS`. For C4 only the trauma settles it; the bone risk is `SUPPORTS`/`NOT_ENTAILED` |
| F5 | PLAN.md §9.5's "dev silver only" audited 40 of about 400 silver cases (10%), where the signed specification says "20% audited" | **Resolved by the team (Nov 1), no amendment:** the audit takes 80 silver train cases, 20% of all ~400 silver, still with two checkers each and no holdout case. The headline is the outcome-change rate (0 of 80 gives 4.6%); the generator-fix line is per label (800 labels, up to 27 errors) (Track C's review of PR #8) |
| F6 | A note naming one leg could get the other leg's exam line | **Fixed:** the side follows the notes' weakness sentences. No dev case changed. The holdout needs the rebuild again (below) |
| F7 | Reviewers from other tracks label gold blind, but the diff holds dev manifests and the copies, and this file gave counts that include gold cases | **Fixed in the docs:** silver-only counts. **In the PR:** reviewers are told which paths not to open |
| F8 | Stale doc lines; tests on tree v0 only; the label reader's holdout guard went by name only; the PT-missing lexicon may miss some care words | **Fixed:** the docs, the v1 tests, and the guard (name, config paths and directory). **Kept for Week 9:** the lexicon check, when the copies are read |

**Holdout, first run (Nov 1, by a person, counts only).**
- The order rebuild passed every check.
- The disjointness check: every template from the holdout's catalog, 0 exact duplicates. Its close matches are not inspected, so the holdout stays blind.
- Silver and `hash-holdout` were written.
- Because the review fixes change the silver rules and the exam side, **the holdout must be run once more** (step 2 below), and its hash recommitted.

## After PR #8 (Nov 2)

**Track A's review, part 1: non-blocking follow-ups, done on `track-b`.**
- **(a) Frozen trees only:** the sheet tools, `batches`, `silver` and the audit refuse a tree past v0 that isn't in `frozen.json` (D-032), with Track C's runner check.
- **(b) Silver reads both banks alike:** a test builds the same orders from bank A and bank B and requires identical silver plans, using every bank wording. So the train audit's result carries over to bank-B orders.
- **(c) No gap note for a prescribed judgment:** the import doesn't ask for a "rubric missing" note on a contradiction, or on C4 and C6.
- **(d) The audit export requires a matching, complete seal** (`--checker`, `--seal-hash`).

**The silver audit sample** was drawn on Nov 2 (`data/splits/silver_audit.v1.json`): 80 silver train cases, with 54 checks for deva and 53 each for teja and ishan. Deva's folder is exported after her seal. Teja and Ishan export theirs after they seal. Verdicts come back sealed, as gold labels do: seal, post the hash, collect (`docs/specs/silver-audit.md`, "Handing verdicts in").

**Track A's review, part 2** (silver rules and the concept map against rubric v1) comes after Track A seals, and may change silver labels. Until it merges, before the Nov 10 freeze, silver-scored numbers are provisional.

## Round-1 agreement and round 2 (Nov 2)

- **Round 1:** 1,200 gold labels from three sealed files. On the shared 30, C10, C15 and C2 fall below κ 0.70 (blind means 0.112, 0.444 and 0.662); 28 status disagreements.
- **Settled** in one call as D-040 (Track A). **Round 2** relabels those three leaves in two parts (`docs/specs/labels-batches.md`, "Round 2"):
  - **2a**, once D-040 merges: the shared 30 and the validation singles;
  - **2b**, after the row freeze: the dev-test singles, and the 20 unused dev-test gold cases labeled in full, 15 by all three for a κ the call didn't see.
- **Dev-test labeled before the freeze (D-042).** Round 1's 20 dev-test singles broke the cards' "By people" rule. It is disclosed in the datasheet. Each row's frozen files are leak-checked against those charts (`docs/specs/dev-test-exposure.md`; clean on Nov 2), and Week 9 reports exposed and unexposed cases apart.

## Round 2a hand-in (Nov 3)

- **All three sealed files are in** `data/gold/labels/round2a/`, each matching its posted hash. Teja's is her D-044 re-seal. Collect's checks pass: one annotator per file, all complete on the 30 shared cases.
- **Relabel κ (C2, C10, C15, `--part relabel --unblinded ishan`):** 1.0 on every pair for all three leaves, with 0 status disagreements and 72 span differences to reconcile. The settle call discussed these cases, so this shows the team now reads D-040 and D-044 alike, not that the rubric alone gets a new reader there. Round 2b's fresh cases measure that.
- **Not merged into `dev.jsonl` yet:** collect waits for D-044's record to merge.

## Silver update after Track A's part 2 (Nov 3)

- **One update** (`docs/specs/silver-labels.md`, "Nov 3 update"): Track A's part-2 items 1 to 7, the audit's C8 finding (the ordering-provider line), and D-040's C2 and C10.
- **Silver dev:** 62 status changes and 282 evidence-only changes. The outcome mix goes from 61/70/69 to 46/70/84; all 15 changed outcomes are approvals that become records requests, from C2.
- **Holdout silver** is regenerated and re-hashed by a person (D-031): items 1, 4, 5 and 7 and the C8 fix apply to it.
- **Track A's Nov 4 fixes** (C4's bone risk, C6's normal exam, C8's undated order; `b46d91f`) change no dev label or manifest. **Holdout rerun after them (Nov 4, by a person, counts only):** 240 manifests and 2,000 silver labels, and `hash-holdout` over its 4 files left `holdout_hashes.v1.json` unchanged. So the fixes moved no holdout label either, and there was nothing to commit. The record gains the gold holdout labels once the steward seals them (D-048).
- **The re-audit** covers every label the update changed on the 80 audit cases, plus every C2, C10 and C15 label: 332 labels on all 80 cases (`data/splits/silver_audit.v1.reaudit.json`; `docs/specs/silver-audit.md`, "The re-audit"). Deva's folder is exported; Teja and Ishan export theirs with their round-2a hash.

## Order of the remaining Phase 2 steps

1. **Done:**
   - G1 (Oct 31);
   - the red-flag field (D-036);
   - PR #6 approved, and tree v1 frozen (D-035);
   - G3 with the weakness exam line (D-037): dev rebuilt and silver dev rewritten on v1 (Nov 1);
   - labeling sheets exported with tree v1 for deva (40 cases: the 30 shared and 10 singles), in `.cache/labeling/round1/`, which is git-ignored. Teja and Ishan each export their own with `--annotator <handle>` from `track-b` (identical bytes).
2. **The holdout, run by a person in their own terminal, outside Claude Code: once more, after the review fixes.** Every command prints counts only. Nobody reads holdout cases between these steps. The first run's backup (`.pre-g1`) is kept.
   1. `POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.order --partition holdout`: the order wordings (bank B), the red-flag field, the weakness exam lines and the onset citations. It backs up both files first.
   2. `uv run python -m policylens.data.notes.disjoint holdout`: every template is from the holdout's catalog, and no holdout template quote is written again in dev.
   3. `POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.labels.silver --tree data/criteria/criteria_tree.v1.json --concept-map data/manifests/concept_map.v1.json --partition holdout`: the holdout manifests and silver labels.
   4. `uv run python -m policylens.data.cases hash-holdout`: `data/splits/holdout_hashes.v1.json`, covering the holdout cases, generation records, manifests and `silver_holdout.jsonl`. It refuses until all four exist.
   5. Commit only the hash file, after the key scan. The holdout files themselves are git-ignored.
3. **The PT-missing copies:** made on Nov 1 from the rebuilt dev-test (B10.1): 10 copies, none skipped, read by nobody. Track B confirms them in Week 9, after the singles are labeled, and labels the copies of silver sources then.
4. **The checkpoint review:** done Nov 1 (above).
5. **One PR from `track-b` to `main`** for Phases 0 to 2, so Track C can score.
