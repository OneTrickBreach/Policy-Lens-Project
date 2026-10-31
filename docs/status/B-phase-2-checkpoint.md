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
3. **The red-flag screen line** gets the same treatment, about 8 wordings per bank, including some that don't say "red flag" ("No history or exam features of fracture, infection, malignancy or cauda equina.").
   - **Silver then recognizes the line by its planted item (`RF-screen`), not by the `WHOLE_GROUP` regex,** so silver no longer depends on the wording either.
   - **The rubric question** of whether such a line is a whole-list denial goes to A7.1 with it.
4. **The PT summary stays canonical.** The FHIR rendering is deterministic and versioned on purpose (D-015): a real structured record reads the same every time, and reading it with a rule is fair. Varying it would need D-015 amended, and Track B doesn't propose that. Instead:
   - the B0 report splits its per-criterion numbers by whether the deciding evidence is note text or code-written text, using the table above;
   - so "B0 matches silver" is read as "B0 reads the form fields". That is expected, and C8, C10 and C12 are form-field criteria by nature.

**What it changes.**
- **The order document's text and its span offsets, and the screen line.** Notes, records and every other span stay byte-identical. Every status stays the same, so the silver outcome mix (66/67/67) is unchanged. The rebuild checks that.
- **B0 rules v0** are retuned by Track C on validation (bank A). Their reported numbers come from dev-test (bank B).

**Cost and timing.**
- **$0 and 0 model calls.** Dev is rebuilt with `policylens.data.notes.order --partition <p>` from the cache, as was done twice on Oct 30. Silver is rewritten after.
- **About half a day of work:** the banks, the partition split, silver's item-based screen rule, the tests (bank disjointness, rates, and the rebuild leaving everything else identical), the dev rebuild and the silver rewrite.
- **It must land before the holdout run.** The holdout is generated with the order already in place, so it needs no rebuild of its own. If it lands after, a person has to rebuild the holdout orders with a new holdout-only command and re-hash them before the freeze. The holdout hashes and the Phase 0–2 PR would move by about half a day.

### G2: Track C is partly unblinded on validation (D-033)

This is disclosed in `docs/datasheet.md`. The B7.2 report runs with `--unblinded <Track C's handle>`.

**Open:** dealing the validation single-labeled gold cases to the two blind labelers only (D-033, Consequences) needs the team's OK before the batch plan is written.

## Order of the remaining Phase 2 steps

1. **The team decides on G1.** If it is accepted, it is built and the dev cases rebuilt (0 calls).
2. **The holdout run.** A person runs it outside Claude Code: generate, then silver, after Track C's `.gitignore` covers the silver holdout file.
3. **The holdout hashes** are committed.
4. **The checkpoint review** fills in this file.
5. **One PR from `track-b` to `main`** for Phases 0 to 2, so Track C can score.
