# The imaging order (B7.1, for tree v0's C8, C10, C12 and C15)

`policylens/data/notes/order.py` writes each case's imaging order with code, never with a model. Real prior-authorization requests carry these fields, and the draft criteria need them in the chart (`data/criteria/draft.md`, "Flags for Track B"):
- an ordering physician and a dated signature (C8);
- the clinical question (C10, and the first half of C15);
- prior lumbar imaging (C12).

```
Imaging order
Study: MRI lumbar spine without contrast.
Indication: sciatica.
Ordered by: treating primary care physician.
Clinical question: assess for disc herniation with nerve root compression.
Prior lumbar imaging: none.
Electronically signed by the ordering physician on 2026-01-02.
```

## Concepts

Two generator concepts are added beside `RF`, `CONS`, `TX`, `ORD` and `EXAM`. They are planned here, not by the partition planner (`injections.py`). So the cases already generated keep their plans, and their cached notes still fit.

| Concept | Line | Status | Span |
|---|---|---|---|
| `ORD` | `Ordered by:` and the signature | unchanged: `MET`, or `NOT_MET` for an NM-ORD template | both lines `SUPPORTING` when signed. An NM-ORD signature is `REFUTING` and the `Ordered by:` line isn't cited, so `NOT_MET` keeps no `SUPPORTING` span |
| `IMG` | `Prior lumbar imaging:` | no prior MRI: `MET` ("none"); prior MRI: `NOT_MET` | the line; for a prior MRI, also the rendered `Procedure: MRI of lumbar spine` line, `REFUTING` |
| `PURPOSE` | `Clinical question:` | `MET` | the line, `SUPPORTING` |

**What the clinical question says.** It comes from the record and the plan, and never contradicts the notes:
- **a red flag:** the condition to rule out, by type (for example "rule out cauda equina compression");
- **no red flag, and TX `MET`:** "surgical planning" or "injection planning", by the referral in the record;
- **otherwise:** "assess for disc herniation with nerve root compression" (radicular) or "assess for degenerative disc disease" (not radicular). These name what the MRI evaluates, which C15's first half needs. With TX `NOT_MET`, C15 is then refuted on both halves.

## The red-flag screen line (option A, agreed with Track A on Oct 30)

- **Why.** Under the proposed whole-group rule for C4–C6 (labeling guide §6), a partial denial such as "denies fever, saddle anesthesia, bowel or bladder changes" leaves the red-flag leaves `NOT_DOCUMENTED`. 170 of the 174 dev cases planned with a negative red-flag screen had only partial denials.
  - Every case without conservative care met then derived a records request for C4.
  - The silver dev mix was 66 approve, 23 escalate and 111 records requests.
- **What.** A code-written line, one of `SCREEN_LINES` ("Red-flag screen: none identified on history and exam." and two others), between the clinical question and the prior-imaging line. It is an `RF` span: `REFUTING`, `NONE`, item `RF-screen`.
- **Where.** Only on a case with no red flag whose plan has RF `NOT_MET`, meaning its notes screen for red flags, and then on about `SCREEN_RATE` (70%) of them. The draw is seeded per case, independent of the omission draws.
  - A case planned silent on red flags stays silent.
  - A red-flag case never gets the line.
- **What it doesn't change.** The RF concept status is unchanged: the notes already deny red flags. The other 30% keep only the notes' partial denials, so the whole-group rule is still tested.
- **The record** sets `order_screened`. On Oct 30 the dev cases got the line on 130 of the 174 eligible cases.

## Omissions ("not documented")

- **Each line may be left out**, with probability `OMIT_RATE` (10%), by a seeded draw on the case ID. The draw is independent of the partition planner and of the other line.
- **Only when no note already settles it.** A note that states prior imaging, or what the MRI is for ("pending the results of a lumbar MRI", "MRI to rule out ..."), makes the case ineligible. Its silver status would otherwise be wrong.
- **What an omission gives:**
  - `PURPOSE` is `NOT_DOCUMENTED`;
  - `IMG` is `NOT_DOCUMENTED` with no prior MRI. With a prior MRI, the rendered record still refutes it, so it stays `NOT_MET` (D-027: the record is always complete).
- **Omissions aren't hard injections.** They don't count towards the at-most-3 rule. The record lists them in `order_omitted`.

## Wording

- **Each value has 2–4 phrasings**, picked by a hash of the case ID, so no single string marks a status.
- **The NM-ORD signature wordings are unchanged.**

## Rebuilding the dev cases (no model calls)

```bash
uv run python -m policylens.data.notes.order --partition validation
```

- **What it changes.** For every case in the partition's file, it rebuilds the order document from the patient's facts and the case's generation record, and swaps it in for the old one. In the record, it replaces the old order-document spans (`ORD`) and adds `IMG`, `PURPOSE` and `order_omitted`.
- **What it leaves alone.** Notes, rendered documents and every other span are untouched, and their offsets are unaffected, because those are different documents.
- **The holdout isn't rebuilt this way.** It is generated after this change, with the new order from the start.

## Tests

- each status and line per state;
- the omission rate is within the Wilson interval over 4,000 case IDs, the two draws are independent, and an omission is refused when a note settles the line;
- an NM-ORD `NOT_MET` has no `SUPPORTING` span;
- the prior-MRI record line is cited, and a missing one is an error;
- the rebuild changes only the order document and its spans: other document IDs, texts and spans are identical before and after;
- every span passes stage 1.
