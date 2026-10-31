# Labeling guide

**Version 0 (B5.3), structure only.** Section 5 is filled in from the 10 paper cases (`docs/labeling-paper-cases.md`), and Section 6 at tree freeze (A7.1, D-020). Until then, label only the paper cases.

Labels come from people (D-007, D-020). No model drafts, pre-fills or checks a gold label.

## 1. What you label

- **One unit is one (case, criterion)** for every leaf criterion of the frozen tree. There is no case-level label: the case outcome is derived from yours by `eval/derive.py` (D-007).
- **Each unit gets:**
  - a **status**;
  - every **evidence span** that bears on the criterion, each with a **stance** and a **support** judgment;
  - **notes**, required where Section 3 says so.
- **Output.** The label becomes a `GoldLabel` (`policylens/schemas/labels.py`) when the sheet is imported (B6.5). The import checks every span with stage 1 and the rules in Section 3. A label that breaks them is refused, not fixed.
- **Annotator IDs** are short team handles agreed in the group, never full names.

## 2. Before you start

- **Stay blind:**
  - never open `data/manifests/`, or anything else that says what the generator planted;
  - don't read `docs/difficulty-taxonomy.md`, the generator's prompts or its templates before you have finished the labeling you're doing;
  - labeling sheets show none of it.
- **Holdout sessions.** Label holdout cases only in a session reserved for them, and never debug or tune the system on what you saw there (PLAN.md §9.4–9.5).
- **Read the whole chart first:** every note and every rendered FHIR document. The deciding sentence is often not in the first note.
- **The request date.** Judge the chart as of the case's request date.

## 3. Statuses

| Status | Use it when | The evidence must then hold |
|---|---|---|
| `MET` | The chart establishes the criterion's claim, and nothing in it establishes the opposite | ≥ 1 `SUPPORTS`/`ENTAILED` span, and no `REFUTES`/`ENTAILED` span |
| `NOT_MET` | The chart establishes that the claim is false, and nothing in it establishes the claim | ≥ 1 `REFUTES`/`ENTAILED` span, and no `SUPPORTS`/`ENTAILED` span |
| `NOT_DOCUMENTED` | The chart establishes neither: it is silent, or says only things that don't settle it | no `ENTAILED` span of either stance (`NOT_ENTAILED` spans are allowed) |
| `NEEDS_JUDGMENT` | The chart establishes both (a contradiction), or the rubric doesn't settle it | any spans; **a note is required** |

- **`NOT_MET` and `NOT_DOCUMENTED` are different answers (D-002).** `NOT_MET` needs a span that really refutes. Silence is never `NOT_MET`.
- **`NEEDS_JUDGMENT` because the rubric doesn't settle the case** means the rubric has a gap (D-020). Say what is missing in the note. Each such label goes on the list of rubric revisions, and the case is relabeled once the rubric is fixed.
- **A `JUDGMENT` or `UNRESOLVABLE` criterion** is labeled `NEEDS_JUDGMENT`, and its spans are still marked: the reviewer sees them. It needs no note and isn't a rubric gap: the note rule above applies only to automatable criteria.

## 4. Evidence spans

- **Verbatim.** Copy the text exactly as it appears, including punctuation and capitalization. Never paraphrase, join two places, or fix a typo.
- **Size.** Take the shortest complete clause or sentence that does the job. Keep the cue that gives it its meaning: "Negative for chills.", not "chills".
- **Which occurrence.** If the same sentence occurs more than once, mark any one; prefer its last occurrence in the chart.
- **Stance is the span's real direction:**
  - `SUPPORTS`: it argues that the claim holds, or looks as if it does;
  - `REFUTES`: it argues that the claim is false.

  A negated mention ("Negative for chills.") is a `REFUTES` span, never a contradicted `SUPPORTS` span.
- **Support:** does the span really do what its stance says?
  - `ENTAILED`: yes;
  - `NOT_ENTAILED`: no, because it names the right thing without settling it. These are the spans stage 2 is tested on.
  - `CONTRADICTED` isn't used in gold v0. With the stance set by the span's real direction, nothing calls for it, and the import (B6.5) refuses it.
- **What to mark:**
  - every span that bears on the decision, including the ones that don't hold up (`NOT_ENTAILED`);
  - text about another body part or an earlier episode that looks like evidence for this criterion: mark it `SUPPORTS`/`NOT_ENTAILED`.
- **What not to mark:** text that bears only on other criteria.

## 5. Hard patterns

*Written from the paper-case labeling notes (B5.3). Each pattern gets a rule and an example quote from a paper case.*

## 6. Per-criterion rubric (D-020)

*One block per leaf of the frozen tree, written by all three at A7.1.*
- **The authority** is the LCD L34220 clause where it is explicit. Where the LCD is silent, it is the ACR Appropriateness Criteria, which people read and no model ever does (D-014).
- **ACR is a citation only:** the topic and variant. Never quote or paraphrase ACR text here, because this file is read by Claude Code.
- **A labeling disagreement** means the block is underspecified: fix the block, then relabel.

### Proposed answers (Track A, Oct 30): proposed, pending A7.1

Track A proposed these after the criteria draft (A5.2) was reviewed. They are **not the rubric yet**: A7.1 confirms or changes them, and all three of us write the full blocks. Until then, label only the paper cases. If a gold label depends on one of these, say so in its note.

| Criterion | Proposed answer |
|---|---|
| `C8.signed_order` | An order whose signature is pending, or which is signed but undated, is `NOT_MET` (the case escalates). That is decided, not proposed. |
| `C4.rf_trauma`, `C5.rf_cancer_infection`, `C6.rf_neurologic` | **Only a denial covering the leaf's whole list, or a statement of "no red flags", makes the leaf `NOT_MET`.** A denial of some of its items ("denies fever, saddle anesthesia, bowel or bladder changes") is `NOT_DOCUMENTED`. Mark it `REFUTES`/`NOT_ENTAILED`: it names the leaf without settling it. |
| Red-flag conditions outside the list | "Suspected tumor", "herniated disc with nerve compression" and "a major neurological problem" are read into C5 and C6 by the rubric (option (b) of the draft's open question), not added as a leaf. |
| `C15.aggressive_treatment` | Without a red flag, an MRI for low back pain or sciatica counts as evaluating degenerative disc disease or a herniated disc. So C15 turns on whether surgery or another aggressive treatment, such as an injection, is under consideration. |
| `C2.conservative_mgmt` | Symptoms present at the latest visit, after at least four weeks of care, count as persisted, even after partial improvement. |
| `C9.findings_documented` | A deficit counts only when a clinician states it as a finding or assessment. **Agreed by Track A (Oct 30):** a coded condition in the record (for example "Condition: Weakness of muscle of lower limb") is a clinician's statement of a finding. A symptom the patient reports ("he notes weakness") isn't. |

Template:

```
### <criterion id>: <short name>   (type: OBJECTIVE | TEMPORAL | JUDGMENT | UNRESOLVABLE)
Claim:            <the leaf's claim, verbatim from the tree>
MET when:         ...
NOT_MET when:     ...
NOT_DOCUMENTED when: ...
NEEDS_JUDGMENT when: ...
Examples:         2–3 quotes with their labels, including the likeliest near-miss
Authority:        LCD L34220, "<clause>"  |  ACR AC: <topic>, <variant>  (citation only)
```

## 7. Agreement and adjudication

- **Shared cases.** All three label the same 30 gold validation cases independently (experiment cards, "Partitions"). B7.2 computes pairwise Cohen's κ per criterion. Below 0.70, that criterion's rubric is rewritten and the cases are relabeled.
- **Reconciling spans.** When annotators agree on a status, they also reconcile their spans, because the evaluation uses one annotator's spans per criterion (`docs/specs/eval.md`).
- **The 25 hardest cases** are adjudicated by the three of us against the rubric. Each is marked `adjudicated`, with `adjudicator = "team"` and a note naming who took part, by handle.

## Changelog

- v0 (2026-10-29): structure, statuses with their evidence rules, span rules. Sections 5 and 6 pending.
- 2026-10-30: Track A's proposed answers recorded in Section 6, marked proposed and pending A7.1. Track A agreed C9's coded-condition reading the same day.
- **The paper-case labels aren't fully blind.** The cases were written to cover the difficulty taxonomy, and the Track B owner, who labels them, owns that taxonomy. So a Track A member labels 4 of the cases **before reading the taxonomy**, and the date is recorded here before Section 5 is written.
- **Gold labelers know the template catalog.** All three review or build from it, so gold labelers know the catalog exists. The datasheet (B12.1) says so.
