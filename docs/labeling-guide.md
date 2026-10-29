# Labeling guide

**Version 0 (B5.3), structure only.** Section 5 is filled in from the 10 paper cases (`docs/labeling-paper-cases.md`), and Section 6 at tree freeze (A7.1, D-020). Until then, label only the paper cases.

Labels come from people (D-007, D-020). No model drafts, pre-fills or checks a gold label.

## 1. What you label

- **One unit is one (case, criterion)** for every leaf criterion of the frozen tree. There is no case-level label: the case outcome is derived from yours by `eval/derive.py` (D-007).
- **Each unit gets:**
  - a **status**;
  - every **evidence span** that bears on the criterion, each with a **stance** and a **support** judgment;
  - optional **notes**: anything you hesitated over.
- **Output.** The label becomes a `GoldLabel` (`policylens/schemas/labels.py`) when the sheet is imported (B6.5). The import checks every span with stage 1, so a quote that isn't verbatim is refused, not fixed.

## 2. Before you start

- **Stay blind.** Never open `data/manifests/` or anything that says what the generator planted. Labeling sheets don't show it.
- **Dev only.** Label holdout cases only in a session reserved for them, and never debug or tune the system on what you saw there (PLAN.md §9.4–9.5).
- **Read the whole chart first:** every note and every rendered FHIR document. The deciding sentence is often not in the first note.
- **The request date.** Judge the chart as of the case's request date.

## 3. Statuses

| Status | Use it when |
|---|---|
| `MET` | The chart establishes the criterion's claim, and nothing in it establishes the opposite |
| `NOT_MET` | The chart establishes that the claim is false, and nothing in it establishes the claim |
| `NOT_DOCUMENTED` | The chart establishes neither: it is silent, or says only things that don't settle it |
| `NEEDS_JUDGMENT` | The chart establishes both (a contradiction), or settling it would take clinical judgment the rubric doesn't give you |

- **`NOT_MET` and `NOT_DOCUMENTED` are different answers (D-002).** `NOT_MET` needs a span that refutes. Silence is never `NOT_MET`.
- **A `JUDGMENT` or `UNRESOLVABLE` criterion** is labeled `NEEDS_JUDGMENT`, and its spans are still marked: the reviewer sees them.

## 4. Evidence spans

- **Verbatim.** Copy the text exactly as it appears, including punctuation and capitalization. Never paraphrase, join two places, or fix a typo.
- **Size.** Take the shortest complete clause or sentence that does the job. Keep the cue that gives it its meaning: "Denies saddle anesthesia.", not "saddle anesthesia".
- **Which occurrence.** If the same sentence occurs more than once, mark any one; prefer the latest note.
- **Stance:**
  - `SUPPORTS`: the span argues that the claim holds;
  - `REFUTES`: it argues that the claim is false.
- **Support:** does the span really do what its stance says?
  - `ENTAILED`: yes;
  - `NOT_ENTAILED`: no, because it names the right thing without settling it;
  - `CONTRADICTED`: the opposite, because the span actually argues the other way.
- **Every span that bears on the decision gets marked,** including the ones that don't hold up (`NOT_ENTAILED`): those are what stage 2 is measured on. Don't mark text about other body parts, episodes or criteria.

## 5. Hard patterns

*Written from the paper-case labeling notes (B5.3). Each pattern gets a rule and an example quote from a paper case.*

## 6. Per-criterion rubric (D-020)

*One block per leaf of the frozen tree, written by all three at A7.1. The authority is the LCD L34220 clause where it is explicit. Where the LCD is silent, the authority is the ACR Appropriateness Criteria, which people read and no model ever does (D-014). A labeling disagreement means the block is underspecified: fix the block, then relabel.*

Template:

```
### <criterion id>: <short name>   (type: OBJECTIVE | TEMPORAL | JUDGMENT | UNRESOLVABLE)
Claim:            <the leaf's claim, verbatim from the tree>
MET when:         ...
NOT_MET when:     ...
NOT_DOCUMENTED when: ...
NEEDS_JUDGMENT when: ...
Examples:         2–3 quotes with their labels, including the likeliest near-miss
Authority:        LCD L34220, "<clause>"  |  ACR AC, <topic and variant>
```

## 7. Agreement and adjudication

- **Shared cases.** All three label the same 30 gold-dev cases independently. B7.2 computes pairwise Cohen's κ per criterion. Below 0.70, that criterion's rubric is rewritten and the cases are relabeled.
- **Reconciling spans.** When annotators agree on a status, they also reconcile their spans, because the evaluation uses one annotator's spans per criterion (`docs/specs/eval.md`).
- **The 25 hardest cases** are adjudicated by the three of us against the rubric, and marked `adjudicated` with the adjudicator's name and a note.

## Changelog

- v0 (2026-10-29): structure, statuses, span rules. Sections 5 and 6 pending.
