# The imaging order (B7.1, for tree v0's C8, C10, C12 and C15)

**Status (Nov 7):** Done. The order's lines are dealt into a tuning bank (train, validation) and a scoring bank (dev-test, holdout) (D-034); C10's characterize wordings are in the tuning bank only.

`policylens/data/notes/order.py` writes each case's imaging order with code, never with a model. Real prior-authorization requests carry these fields, and the draft criteria need them in the chart (`data/criteria/draft.md`, "Flags for Track B"):
- an ordering physician and a dated signature (C8);
- the clinical question (C10, and the first half of C15);
- prior lumbar imaging (C12).

A dev-test order, as a fielded form and as prose (wordings from bank B, below):

```
Diagnostic imaging order
Study: MRI lumbar spine without contrast.
Working diagnosis: sciatica.
Referring provider: treating primary care physician.
Reason for exam: Rule out a herniated disc with nerve root compression.
No previous MRI of the lumbar spine.
Signed and dated 2026-01-02 by the ordering physician.
```

```
Outpatient imaging request
Exam: MRI lumbar spine w/o contrast. Diagnosis: low back pain. Ordered by the treating primary care physician. Requested to evaluate for degenerative disc disease. Prior lumbar imaging: none.
Signed: ordering physician, 2026-01-02.
```

## Concepts

Two generator concepts are added beside `RF`, `CONS`, `TX`, `ORD` and `EXAM`. They are planned here, not by the partition planner (`injections.py`). So the cases already generated keep their plans, and their cached notes still fit.

| Concept | Line | Status | Span |
|---|---|---|---|
| `ORD` | the ordering-provider line and the signature | unchanged: `MET`, or `NOT_MET` for an NM-ORD template | both lines `SUPPORTING` when signed. An NM-ORD signature is `REFUTING` and the ordering-provider line isn't cited, so `NOT_MET` keeps no `SUPPORTING` span |
| `IMG` | the prior-imaging line | no prior MRI: `MET` ("none"); prior MRI: `NOT_MET` | the line; for a prior MRI, also the rendered `Procedure: MRI of lumbar spine` line, `REFUTING` |
| `PURPOSE` | the clinical question | `MET` | the line, `SUPPORTING` |

**What the clinical question says.** It comes from the record and the plan, and never contradicts the notes:
- **a red flag:** the condition to rule out, by type (for example "rule out cauda equina compression");
- **no red flag, and TX `MET`:** surgical or injection planning, by the referral in the record;
- **otherwise:** a disc herniation with nerve root compression (radicular) or degenerative disc disease (not radicular). These name what the MRI evaluates, which C15's first half needs. With TX `NOT_MET`, C15 is then refuted on both halves.

## The red-flag field (D-036, Nov 1)

- **History.**
  - **Oct 30–31:** about 70% of no-red-flag orders whose notes screen for red flags carried a whole-list denial.
  - **Oct 31:** G1 dropped it.
  - **Nov 1:** it came back as a banked field. Rubric v1 makes a screen refute only the leaf whose items it names, and our notes rarely name trauma. Without the field, silver's mix fell to 66/23/111.
- **What.** One of `screen_rf` (wordings built on "red flag") or `screen_other` (other words, such as "Screen for serious spinal pathology: negative.").
  - Each list is dealt into banks A and B separately, so each bank holds two of each kind.
  - A case's wording is picked from its bank's four.
  - Every wording denies the whole screen, so under rubric v1 (Q18, "or the order's red-flag field") it refutes every red-flag leaf.
- **Where.**
  - **Eligible cases:** only a case with no red flag whose plan has RF `NOT_MET`, meaning its notes screen for red flags.
  - **The draw:** of those, the seeded `screen_draw` picks about `SCREEN_RATE` (70%). It is the same draw as Oct 30–31, so the same cases carry it: 94 of the 200 silver dev cases.
  - **Excluded:** a case planned silent on red flags stays silent, and a red-flag case never gets the field.
- **Position.** After the clinical question, in every field order (`LINE_ORDERS`), on its own line in a form and inside the paragraph in prose.
- **In the record.** It is an `RF` span: `REFUTING`, `NONE`, item `RF-screen`. The record sets `order_screened`. The RF concept status is unchanged.
- **Silver** reads it by its `RF-screen` item on tree v1 (G3), since half the wordings don't say "red flag".

## Omissions ("not documented")

- **Each line may be left out**, with probability `OMIT_RATE` (10%), by a seeded draw on the case ID. The draw is independent of the partition planner and of the other line.
- **Only when no note already settles it.** A note that states prior imaging, or what the MRI is for ("pending the results of a lumbar MRI", "MRI to rule out ..."), makes the case ineligible. Its silver status would otherwise be wrong.
- **What an omission gives:**
  - `PURPOSE` is `NOT_DOCUMENTED`;
  - `IMG` is `NOT_DOCUMENTED` with no prior MRI. With a prior MRI, the rendered record still refutes it, so it stays `NOT_MET` (D-027: the record is always complete).
- **Omissions aren't hard injections.** They don't count towards the at-most-3 rule. The record lists them in `order_omitted`.

## Wording: two banks (G1, D-034)

- **One list per value, two banks.** Each value's wordings are one list in `WORDINGS`. The values are the header, study, indication, ordering provider, clinical-question label, lead-in and value (per kind), prior imaging (none, or a prior MRI), and the signature (signed, NM-ORD-01, NM-ORD-02).
  - `deal()` sorts each list by a seeded hash of each wording (`DEAL_SEED = "order-banks-v1"`) and deals it alternately: bank A for train and validation, bank B for dev-test and the holdout.
  - Every list has an even length, so each bank gets half: 3 or 4 wordings per value.
  - Within its bank, a case's wording is picked by a hash of its case ID.
- **The clinical question** is a label ("Reason for exam:", then a capitalized value) or a lead-in ("Requested to", then a lower-case value). Labels and lead-ins are dealt separately, so each bank has the same share of lead-ins.
- **Only real order-form wording.** Nothing is written to dodge a regex. The NM-ORD wordings keep the catalog's meanings: unsigned, and signed but undated.
- **The layout doesn't depend on the bank.** A seeded per-case draw makes the order a fielded form (one line per field) or one prose paragraph (`PROSE_RATE`, 30%). A second draw puts the fields in one of `LINE_ORDERS`. The header always comes first and the signature last. So both banks get the same mix of layouts, omissions and statuses; only the words differ.
- **Systems tune on bank A only** (train and validation). Dev-test and the holdout give reported numbers.

## Rebuilding committed cases (no model calls)

Since Nov 1 the rebuild also rebuilds what code adds to the record after the notes: the weakness exam result and the onset citation (`docs/specs/record-extras.md`, D-037). `check_rebuild` leaves those out of its "unchanged" comparison, as it does the order.

```bash
uv run python -m policylens.data.notes.order --partition validation   # train, dev-test likewise
```

- **What it changes.** For every case in the partition's file, it rebuilds the order document from the patient's facts and the case's generation record, and swaps it in for the old one. In the record, it replaces the old order document's spans (the `RF-screen` span among them) and the `ORD`, `IMG` and `PURPOSE` spans, and sets `order_omitted` and `order_layout`.
- **What it checks before writing anything** (`check_rebuild`):
  - every other document is unchanged;
  - every span outside the order is unchanged;
  - every status is unchanged;
  - every span's quote matches its text and passes stage 1.

  If any case fails, nothing is written, and the command names the failed checks with counts only.
- **Oct 31 dev rebuild (G1):** all 280 orders; among the 200 silver cases, 32 with an omitted line and 59 in prose. All checks passed. Every note, record document, status and omission is identical to the files before it. Every `RF-screen` span is gone, and no dev-test order carries a bank-A wording.
- **Nov 1 dev rebuild (D-036):** the red-flag field is back on exactly the cases that carried it before G1 (94 of the 200 silver cases).
  - **Wording:** 71 wordings without "red flag" and 59 with it, each from its case's own bank.
  - **Checks:** they all passed again. Every note, record document, status and omission is unchanged.

### The holdout (run by a person, outside Claude Code)

```bash
POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.order --partition holdout
```

- **It refuses** inside Claude Code (`CLAUDECODE` set), and without `POLICYLENS_LLM_OFFLINE`, so that no model can be called.
- **Paths** come from `policylens.config`, through `case_io.holdout_path()` and `generate.record_path("holdout")`.
- **It runs the same checks**, and writes nothing if any fails.
- **Before writing,** it copies both files to `<name>.pre-g1` beside themselves, inside the guarded directory. A rerun keeps the first backup.
- **It prints counts only:** orders rebuilt, omitted lines and prose orders, never a case ID or text.

## Tests

- each status and line per state;
- the omission rate is within the Wilson interval over 4,000 case IDs, the two draws are independent, and an omission is refused when a note settles the line;
- an NM-ORD `NOT_MET` has no `SUPPORTING` span, and a signed signature carries its date;
- the prior-MRI record line is cited, and a missing one is an error;
- **banks:**
  - every list is even and unique, and is dealt in half into two disjoint banks;
  - the deal doesn't depend on list order;
  - train and validation orders carry no bank-B wording, and dev-test and holdout orders no bank-A wording;
  - the same case in a tuning and a scored partition gets the same layout, omissions, statuses and span concepts;
- **layout:** the prose rate is within its Wilson interval, every field order is used, and both layouts keep the header first, the signature last and spans that pass stage 1;
- **the red-flag field:**
  - it goes only on eligible cases that win the draw;
  - each bank has wordings with and without "red flag", and only the field speaks of red flags;
  - the draw is the Oct 30–31 one, and close to 70%;
  - both layouts stay valid;
  - a rebuild replaces an old screen line with the banked field;
  - generated records say whether the order carries it;
- no order wording names a catalogued template;
- **the rebuild:**
  - it changes only the order document and its spans, and is idempotent;
  - `check_rebuild` names a changed document, a changed status and a moved span, with no case text;
- **the holdout rebuild** (in `tmp_path` only):
  - it refuses inside Claude Code and without the offline flag;
  - it backs up, rewrites and prints counts only, the red-flag field among them;
  - a failed check writes nothing;
  - its paths come from config.
