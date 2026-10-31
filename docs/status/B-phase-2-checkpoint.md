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

**What the wording looks like now:**
- **Field labels never vary:** "Clinical question:", "Prior lumbar imaging:", "Ordered by:".
- **Some values have one wording only.** The `MET` prior-imaging line is always "Prior lumbar imaging: none."
- **The clinical question's phrase set tracks its plan.** "surgical planning"/"injection planning" appear exactly when TX is `MET`.
- **The screen line** has 3 wordings, and all of them say "red flag".
- **The PT summary** is one canonical rendering, by design (D-015).

**Proposal (not built; needs the team's OK).** 0 paid calls: everything is rebuilt from the cache, for dev and holdout alike.

1. **Partition-disjoint wording.** Every code-written line draws from one of two phrase banks, like the note templates' partition gating (`templates.py`):
   - bank A for train and validation, where systems are tuned;
   - bank B for dev-test and the holdout, where they are scored.

   A rule tuned on validation then meets wording it hasn't seen when it is scored, which is the honest test. This is the main fix: no fixed set of phrasings survives being tuned on, however large.
2. **Larger, structurally varied banks for the order.**
   - **Labels and values:** about 6–8 wordings per value, field labels included ("Clinical question:", "Reason for exam:", "Question for radiology:"), and several negative forms for prior imaging ("No previous lumbar MRI.", "First lumbar MRI.").
   - **Layout:** sometimes a fielded form, sometimes one prose paragraph, with lines in a varied order.
   - **Unchanged:** statuses, omission draws, the NM-ORD wordings' meanings, and which line carries which concept.
3. **The red-flag screen line is dropped** (decided by Track B, Oct 31). Rubric v1's Q4 makes any documented screen refute every red-flag leaf, so the line is no longer needed. On all 94 silver dev cases that carry it, the notes also deny red flags. Those cases' red-flag leaves stay `NOT_MET`, now settled by note text, and 3 code-only labels go from each of them.
4. **The PT summary stays canonical.** The FHIR rendering is deterministic and versioned on purpose (D-015): a real structured record reads the same every time, and reading it with a rule is fair. Varying it would need D-015 amended, and Track B doesn't propose that. Instead:
   - the B0 report splits its per-criterion numbers by whether the deciding evidence is note text or code-written text, using the table above;
   - so "B0 matches silver" is read as "B0 reads the form fields". That is expected, and C8, C10 and C12 are form-field criteria by nature.

**What it changes.**
- **The order document's text and its span offsets, and the screen line's removal.** Notes, records and every other span stay byte-identical. Every status stays the same, so the silver outcome mix (66/67/67) is unchanged. The rebuild checks that.
- **B0 rules v0** are retuned by Track C on validation (bank A). Their reported numbers come from dev-test (bank B).

**Status:** waiting on Ishan's answer. Nothing is built until then.

**Cost and timing.**
- **$0 and 0 model calls.** Dev is rebuilt with `policylens.data.notes.order --partition <p>` from the cache, as was done twice on Oct 30. Silver is rewritten after.
- **About half a day of work:** the banks, the partition split, silver's item-based screen rule, the tests (bank disjointness, rates, and the rebuild leaving everything else identical), the dev rebuild and the silver rewrite.
- **The holdout is already generated** (240 cases, Oct 31; not yet hashed or labeled). So it is rebuilt from the cache as well, by a person, with a holdout-only `order --partition holdout` command:
  - the command refuses inside Claude Code, backs up the holdout files inside the guarded directory, checks that every non-order document and every status is unchanged, and prints counts only;
  - it runs with `POLICYLENS_LLM_OFFLINE=1`, so any model call fails;
  - only then come the holdout silver labels, `hash-holdout` and the hash commit.

### G3: Silver under rubric v1 (A7.1)

**Status:** Track B accepted three push-backs on Track A's rubric draft (`data/criteria/rubric.v1.md` on `track-a`), and they are with Track A. Nothing is built until Track A confirms them and freezes tree v1.

**The push-backs:**
1. **C9:** a clinician's symptom history and a coded diagnosis aren't findings. An exam finding, a clinician-stated finding or a coded finding (a deficit) is. Otherwise C9 can never be `NOT_DOCUMENTED`, and 10 silver dev cases flip from a records request to approval.
2. **C2:** a quote that the patient has tried no conservative care is `NOT_MET`.
3. **Q13:** patient interest the physician only records is `NEEDS_JUDGMENT` only when nothing else settles C15. A recorded decline still makes C15 `NOT_MET`.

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

**Open:** dealing the validation single-labeled gold cases to the two blind labelers only (D-033, Consequences) needs the team's OK before the batch plan is written.

## Order of the remaining Phase 2 steps

1. **Waiting:**
   - Ishan's answer on G1;
   - Track A's answer on the push-backs, and tree v1's freeze (G3).
2. **Track B builds** G1 and G3, then rebuilds dev from the cache (0 calls) and rewrites silver dev on tree v1.
3. **A person rebuilds the holdout** orders and record spans from the cache, outside Claude Code. The holdout's 240 cases were generated on Oct 31.
4. **Holdout silver labels and `hash-holdout`** follow, and the hashes are committed. Both `.gitignore` rules are in.
5. **The checkpoint review** fills in this file.
6. **One PR from `track-b` to `main`** for Phases 0 to 2, so Track C can score.
