# Inter-annotator agreement (B7.2)

**Status (Nov 7):** Rounds 1 and 2a scored. Gold settle Part A adjudicated (Nov 6). Part B, the 179 span differences, is under way. Round 2b's κ follows the row freeze (D-042).

`policylens/labels/agreement.py` reads people's `GoldLabel`s and reports how far the annotators agree. Silver labels (`silver:*` annotators) are ignored. It also lists what the team must settle before `eval/derive.py` can use the labels. It never changes a label.

```bash
uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl [--tree <tree.json>] [--out <report.json>]
```

**One part of a relabel round** (`--plan <round plan> --part relabel|fresh`): κ over that part's cases only (`docs/specs/labels-batches.md`, "Round 2").
- **On the round's leaves only,** so the other leaves' round-1 labels on the same cases don't count.
- **On every leaf** when the part's cases are all labeled in full, as 2b's fresh cases are.
- **A part with no cases is refused,** such as 2a's `fresh`.

## Cohen's κ, pairwise, per criterion

- **A unit** is one (case, criterion) that two or more annotators labeled.
- **For each criterion and each pair** of annotators, over the units both labeled:
  - p_o is the share with the same status;
  - p_e is Σ over statuses of p_a(s)·p_b(s), each annotator's own share of that status over those units;
  - κ = (p_o − p_e) / (1 − p_e).

  The categories are the four statuses. `NOT_MET` and `NOT_DOCUMENTED` stay apart (D-002).
- **Independent labels only.** An `adjudicated` label (the settle's, annotator `team`, guide §7) is never one side of a pair, so a settle leaves κ unchanged.
- **When p_e = 1**, both annotators used one and the same status on every unit, so κ is undefined. It is reported as `null` with the reason, never as 1.0.
- **Per criterion**, the report gives each pair's n, p_o and κ, and the mean κ over the pairs that have one. A criterion whose mean κ is below **0.70** is flagged: its rubric block is rewritten and its units relabeled (PLAN.md §9.5).
- **No confidence interval** is computed. With 30 shared cases a κ interval is wide, so the report states n beside every κ.
- **With `--tree`,** a leaf with no shared units is listed, so a missing criterion can't pass unnoticed.

## Unblinded annotators (D-033)

Track C's labeler saw the validation concept manifests while tuning B0, before any gold label existed. So B7.2 runs with `--unblinded <Track C's handle>` (repeatable):
- **Every pair** with that handle carries `"unblinded": [handle]`, and the summary stars it.
- **Each criterion** also gets `blind_mean_kappa`, the mean over pairs without an unblinded annotator, and `blind_below_threshold`. "REWRITE RUBRIC" is shown when either mean is below 0.70. If the two means disagree, the team decides, with both in front of it.
- **Settle entries.** A status disagreement or span difference that involves the handle names it. A span difference whose `used` annotator is the handle has `"used_unblinded": true`.
- **The report** records `"unblinded"` and `"unblinded_why": "D-033"`.

The run omits the flag only if D-033 is superseded.

## What the team settles

- **Status disagreements.** These are the units where annotators gave different statuses and no label is `adjudicated`. Each is listed with every annotator's status. It is settled by a rubric fix and a relabel, or by adjudication (guide §7). `derive.py` refuses the labels until then.
- **Span differences.** These are the units where every status agrees but the evidence differs. Evidence is compared as the set of (document, start, end, stance, support).
  - The list names the annotator whose spans `derive.py` will use (`docs/specs/eval.md`, C7.2): the first blind handle in sort order. With `--unblinded`, an unblinded annotator's spans are used only where no blind annotator labeled the unit, and such an entry is marked `used_unblinded`.
  - The team agrees the spans, and they are written as **one adjudicated label per unit** (Part B, below), so every labeler's own label stays as they gave it. (Before the Nov 7 settle, the plan was for that annotator to re-import their sheet.)
  - A unit with an adjudicated label is skipped, because the adjudicated label wins.

## Settling span differences (Part B, `labels/span_settle.py`)

The units are split by leaf between two proposers. Each fills a sheet, and the other two OK it. The Track C labeler confirms but doesn't propose, because their validation labels are unblinded (D-033).
- **`sheet --proposer <handle> --leaves C2 C6 ...`** writes one row per pending span difference on those leaves, with `--reopen <case>:<criterion>` adding an adjudicated unit whose spans are still open.
  - Columns: `case_id`, `criterion`, `status` (agreed), `kind` (`contained`: every agreeing labeler's spans fall within one of theirs; `differing`; `adjudicated` for a reopened unit), `used_now`, each labeler's numbered spans (quote, stance/support, document and offsets).
  - Then the proposer's three columns: `final_spans` (`union`, a labeler's handle, or `custom`), `custom_spans` (`deva:2, ishan:1`, or a new span as `<document_id> <start>-<end> <STANCE>/<SUPPORT>`), and `note`.
- **`import --settled-on <date> <sheets>...`** reads every sheet together and writes one adjudicated label per unit into `data/gold/dev.jsonl` (annotator and adjudicator `team`, a note naming the three, the choice and the proposer's note). It writes nothing if any row is refused:
  - an empty or unknown `final_spans`, or `custom_spans` beside another choice;
  - a status that differs from the agreed one: a span settle never changes a status;
  - a handle whose label gave another status;
  - a `union` holding one span with two stances or supports;
  - a custom reference to no span, or a new span outside its document;
  - evidence that breaks the guide's §3 rules for the status (`sheets._status_rules`);
  - a CONTRADICTED span, which gold v0 doesn't use (guide §4);
  - a span that stage 1 refuses against its case (`verify.span.check_label`, as the sheet import runs it), whether it comes from a union, a handle or a custom pick;
  - a unit that is neither a pending span difference nor adjudicated, or one on two rows.
- **Union and handles** take only the labelers who gave the agreed status. A new span's quote is cut from the document at its offsets, so it is verbatim by construction.
- **Afterwards,** in the same change: the data version and the fast-gate baseline are rewritten (the labels hash changes, D-046), and κ is unchanged, since adjudicated labels never enter it.

## Refusals

- **Holdout labels.** A labels path whose name contains `holdout` is refused. Holdout agreement, if it is ever run, is a person's job at a scheduled read.

## Tests

- κ equals a hand computation on a small table.
- A relabel round's part scores its own cases on the round's leaves only, or on every leaf when they are labeled in full. Only `relabel` or `fresh` is accepted as a part, and an empty part is refused.
- p_e = 1 gives an undefined κ, never 1.0; perfect agreement with varied statuses gives 1.0.
- `NOT_MET` against `NOT_DOCUMENTED` counts as a disagreement.
- Silver annotators are ignored.
- An adjudicated label is not a labeler in κ.
- A criterion under 0.70 is flagged; one at 0.70 is not.
- Status disagreements are listed; an adjudicated unit isn't.
- A span difference names the first-sorting annotator; identical spans give no entry.
- Part B (`tests/labels/test_span_settle.py`): the sheet numbers each labeler's spans and marks the kind; every choice gives one adjudicated `team` label, after which the unit is settled and κ unchanged; each refusal above is raised with its line (CONTRADICTED and stage 1 included), and one bad row writes nothing; a reopened adjudicated unit unions only the labelers who agreed.
- A holdout-named path is refused.
- An unblinded annotator's pairs are marked and left out of the blind mean; the settle entries involving them name them, and the summary stars them and cites D-033.
