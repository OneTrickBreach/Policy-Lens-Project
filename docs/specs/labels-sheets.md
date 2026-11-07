# Labeling sheets (B6.5)

**Status (Nov 7):** Done. Used for every gold round, and by the holdout labeling tool (`split="holdout"`, D-048).

`policylens/labels/sheets.py` exports what a person needs to label a case against the tree, and imports the filled sheet as `GoldLabel`s. Labels come from people (D-007, D-020): nothing here suggests, pre-fills or checks a label's judgment, only its form.

```bash
uv run python -m policylens.labels.sheets export --cases data/cases/dev/validation.jsonl --tree <tree.json> --out <dir> [--case-ids ...]
uv run python -m policylens.labels.sheets import --cases ... --tree ... --sheet <file.csv> --annotator <handle> --labeled-on 2026-11-01 --out data/gold/dev.jsonl
```

## Export (blind)

For each case, two files:
- **`<case_id>.md`, the chart.** Every document with its ID, kind and source, and its text exactly as stored. That's every rendered FHIR document and every note, in case order.
- **`<case_id>.csv`, the sheet.** One row per leaf criterion, with these columns:

  `case_id, criterion_id, claim, policy_clause, status, document_id, quote, start_char, stance, support, notes`

  Only the first four are filled in. `claim` is the leaf's claim, which the status answers (guide §3). `policy_clause` is the policy text it comes from, shown for reference: a clause can be worded the other way round, like C15's "...is not considered medically necessary when...". A criterion with more than one span gets one row per span, with its status repeated.

**Blindness (labeling guide §2).** A sheet never contains a manifest, a planted span, a template ID, an injection or an intended status, and its case files carry none either. A test checks the exported text for every such field name.

## Import

**One `GoldLabel` per (case, leaf criterion).** Annotator and date come from the command line, and annotator handles are short team handles, never names (guide §1).

**Every row is checked, and every problem is reported together with its row number.** Nothing is written unless the whole sheet passes:
- **IDs.** The case is in `--cases`, and the criterion is a leaf of the tree. Every leaf of every case on the sheet is labeled.
- **Status** is one of the four, and the same on every row of a criterion.
- **Spans.**
  - The quote is copied exactly: whitespace and punctuation count.
  - It must occur in the named document. With `start_char` the span is exactly there, and must match. Without it, a quote that occurs more than once is an error, so the labeler adds `start_char`.
  - The span is built with `Document.span` and checked with `policylens.verify.span.check_label`.
- **Stance and support.**
  - Stance is `SUPPORTS` or `REFUTES`; support is `ENTAILED` or `NOT_ENTAILED`.
  - `CONTRADICTED` is refused in gold v0 (guide §4).
- **Status against evidence** (guide §3):

  | Status | Needs | Must not have |
  |---|---|---|
  | `MET` | ≥ 1 `SUPPORTS`/`ENTAILED` | any `REFUTES`/`ENTAILED` |
  | `NOT_MET` | ≥ 1 `REFUTES`/`ENTAILED` | any `SUPPORTS`/`ENTAILED` |
  | `NOT_DOCUMENTED` | — | any `ENTAILED` span |

- **`NEEDS_JUDGMENT`** needs a note, unless the leaf is typed `JUDGMENT` or `UNRESOLVABLE`.
- **Split.** A holdout case is refused. Holdout labels are written only by a labeling session a person runs, to the guarded path in `policylens.config`.

**A judgment the rubric prescribes needs no note.** `NEEDS_JUDGMENT` on an automatable leaf needs a note naming the rubric gap, except where rubric v1 itself prescribes it (`rubric_prescribes_judgment`): a contradiction, meaning an `ENTAILED` quote of each stance, and C4 and C6 (`RUBRIC_JUDGMENT`).

**Red flags.** `red_flags_for(tree)` reads the tree's red-flag leaves from `data/criteria/red_flags.<version>.json`. It raises if the file is missing or names another tree version: with no red flags, the import would refuse rubric v1's screen exception. The sheet import, `batches seal` and the audit report all use it.

**Excel's "CSV UTF-8".** It starts a saved sheet with a byte-order mark. Sheets are read with `utf-8-sig` (`SHEET_ENCODING`, here and in `batches seal`), and `import_sheet` drops a stray mark too, so the first column's name still matches.

**Output.** Labels are merged into the output file, keyed by (case, criterion, annotator), so several annotators per case are kept (B7.2) and a re-import replaces only that annotator's labels. The file is sorted for stable diffs.

## Tests

On the pipeline fixture's tree and cases, plus generated-shape cases:
- **Round trip:** export, fill in, import, giving the same `GoldLabel`s.
- **Refused, each with its row number:**
  - an inexact quote;
  - an ambiguous quote without `start_char`;
  - a missing leaf;
  - an unknown criterion;
  - mixed statuses for one criterion;
  - each status/evidence violation;
  - `CONTRADICTED`;
  - `NEEDS_JUDGMENT` without a note on an automatable leaf;
  - a holdout case.
- **Blindness:** no manifest field names in any exported file.
- **Merging:** two annotators' labels for the same case both survive.
