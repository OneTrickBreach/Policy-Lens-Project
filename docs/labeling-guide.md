# Labeling guide

**Version 0 (B5.3).** Section 5 is written from the 10 paper cases (`docs/labeling-paper-cases.md`), and Section 6 is filled in at tree freeze (A7.1, D-020). Until then, label only the paper cases.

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

*Written on 2026-10-31 from the Track B owner's labels of the 10 paper cases (B5.3). **If you still have paper cases to label, don't read this section until you have finished them.***

- **How to read a rule.** Each rule has an example quote from a paper case (`PC-nn`), with its label written as stance/support.
- **Three kinds of rule:**
  - *(proposed)* follows Track A's proposed answers (Section 6) and stands until A7.1;
  - *(open: Qn)* is the default to use until the team answers question Qn (5.9). A label that depends on it says so in its note;
  - everything else follows from Sections 3 and 4.

### 5.1 Every criterion

- **Label every leaf, even one the case doesn't need.** The tree decides what matters, not the labeler. PC-03 has a cancer red flag, and its C2 is still labeled.
- **A repeated sentence: mark its last occurrence** (Section 4). Copied-forward notes repeat whole blocks: "Low back pain began in May after moving furniture." occurs three times in PC-09. The sheet's `start_char` column records which occurrence you marked.
- **Copied-forward text.** The deciding sentence can sit between copied blocks ("Interval update 2026-08-19: Completed seven weeks of physical therapy, ..."). A carried-forward medication list that leaves out a later drug doesn't refute that drug: it is stale. Whether carried-forward *negatives* count as current documentation is open (Q11).
- **Look-alikes point either way.** Text about another test, body part or episode that looks like evidence gets the stance it *looks* like, with `NOT_ENTAILED`. This extends Section 4 to `REFUTES`. For C12 ("has not had a previous lumbar MRI"), "known multilevel degenerative disc disease on X-ray from 2024." looks like prior imaging: `REFUTES`/`NOT_ENTAILED`, because an X-ray isn't an MRI.
- **A contradiction: both sides are `ENTAILED`**, the status is `NEEDS_JUDGMENT`, and the note names both documents. Each side establishes its claim on its own; that is what makes it a contradiction (Section 3). Neither the patient's report nor the source record wins (open: Q1). PC-01, C2:
  - "Reports she completed six weeks of physical therapy over the summer with no improvement." `SUPPORTS`/`ENTAILED`;
  - "Patient attended 2 of 12 scheduled visits (2026-06-30, 2026-07-07)." `REFUTES`/`ENTAILED`.

  Never `CONTRADICTED`: gold v0 doesn't use it, and the sheet import refuses it (Section 4). The stance already carries the direction.
- **The status must fit its spans** (Section 3). `NOT_MET` needs at least one `REFUTES`/`ENTAILED` quote, and the import refuses a `NOT_MET` whose refuting quotes are all `NOT_ENTAILED`. If a quote settles the leaf under the rubric, mark it `ENTAILED`. If none does, the status is `NOT_DOCUMENTED`.
- **Silence is never `NOT_MET`**, even when the claim is about what the record documents (C9, C10). "The record doesn't document an MRI-dependent change" is `NOT_DOCUMENTED` (D-002).
- **A gold status isn't the pipeline's leaf rule.** A `NOT_DOCUMENTED` label may carry `SUPPORTS`/`NOT_ENTAILED` quotes (Section 3). How the pipeline would aggregate them doesn't change the label.
- **Quote the shortest passage that does the job** (Section 4). For C8 that is the signature sentence, not the whole order.
- **A span is judged on its own.** It is `ENTAILED` only if it settles the claim by itself. Sentences aren't added up to reach `MET` or `NOT_MET` (open: Q2). PC-08's "Started physical therapy last week and has had one session so far." and "Taking ibuprofen for the past ten days." are each `REFUTES`/`NOT_ENTAILED`, so C2 is `NOT_DOCUMENTED`.
- **A whole list sentence is quoted once per leaf it bears on.** "No history of cancer, no fever or chills, no unexplained weight loss, no recent trauma, ..." goes under C4, C5 and C6. Whether one clause of it ("no recent trauma") is an acceptable quote is open (Q3).

### 5.2 Red flags (C4, C5, C6)

- **A partial denial is `NOT_DOCUMENTED`** *(proposed)*: `REFUTES`/`NOT_ENTAILED`, marked under each leaf whose items it names. "No fever, no weight loss, no bowel or bladder changes." goes under C5 and C6. This holds however many items are denied: PC-05 denies 7 of C5's 8 but never mentions a recent bacterial infection, so C5 is `NOT_DOCUMENTED` (open: Q4).
  - **Track A's labels read it the other way:** a documented screen makes every red-flag leaf `NOT_MET`, even one whose items it never names (5.10). The rubric draft decides Q4 that way. Until A7.1 merges it into Section 6, keep this rule and note any label that depends on it.
- **A normal exam denies only the exam items.** "Neurologic exam normal." and "Strength 5/5 throughout, sensation intact." are `REFUTES`/`NOT_ENTAILED` on C6. Saddle anesthesia, bladder dysfunction and sphincter laxity are still open.
- **A plain-words denial denies its item.** "Weight stable." denies unexplained weight loss. "Pain is not worse lying down or at night." denies night or supine pain. "no saddle numbness" denies saddle anesthesia; whether it also denies perianal or perineal sensory loss is open (Q5).
- **A trauma denial covers both C4 items.** "No recent fall or trauma." makes C4 `NOT_MET`, `REFUTES`/`ENTAILED`, even with osteoporosis unmentioned. Whether "recent" narrows it is open (Q6).
- **Exertion is not trauma.** An onset "after gardening" or "after moving furniture" is `SUPPORTS`/`NOT_ENTAILED` on C4. A slip or a fall is minor trauma: "65-year-old man slipped on a wet step and landed on his buttocks."
- **Minor trauma with osteoporosis in doubt is `NEEDS_JUDGMENT`**, with a note. "Potentially osteoporotic" isn't defined (open: Q7). In PC-10, "No history of osteoporosis; DEXA in 2025 normal." is `REFUTES`/`NOT_ENTAILED` on C4.
- **Radicular symptoms alone aren't C6.** Radiating pain or tingling with no deficit on exam is `SUPPORTS`/`NOT_ENTAILED`: "Indication: right lower-extremity radicular pain.", "intermittent tingling in the left foot". Read the other way, almost every sciatica case would be a red-flag case (open: Q8).
- **A resolved deficit is an earlier episode:** `SUPPORTS`/`NOT_ENTAILED` (Section 4). "Numbness in the left thigh that started after the fall has resolved." It is not a refutation of C6.

### 5.3 Conservative care (C2)

- **A referral or a start isn't a trial.** "Referred to PT in March." is `SUPPORTS`/`NOT_ENTAILED`, and so is a medication taken "as needed" with no duration.
- **Symptom duration isn't care duration.** "...radiating down the left leg below the knee for five weeks after gardening." is `SUPPORTS`/`NOT_ENTAILED` (a look-alike).
- **Silence is `NOT_DOCUMENTED`, however long the symptoms.** PC-06 has three months of pain and no word of treatment.
- **Persisted** *(proposed)*: "only minimal relief", "Pain stable", "Progress plateaued" and "Pain unchanged" all count. Exactly four weeks counts: "Completed four weeks of physical therapy (8 visits) and daily home exercise without improvement."
- **Symptoms shorter than four weeks make C2 `NOT_MET`**, citing the symptom duration as `REFUTES`/`ENTAILED`: "...presenting with two weeks of constant low back pain..." Care can't have lasted longer than the symptoms (open: Q9).

### 5.4 The order (C8)

- **A pending or unsigned order is `NOT_MET`** (decided): "Order pended; awaiting physician signature." `REFUTES`/`ENTAILED`.
- **"The ordering physician" is read as the treating physician** when the same visit note plans the MRI. The order itself never says "attending" or "treating" (open: Q10).

### 5.5 Findings (C9)

- **C9 asks whether findings and prior treatment are documented, not whether they make the MRI worthwhile.** PC-07's physician says imaging won't change the plan, and C9 is still `MET`. That sentence goes under C10 (open: Q12).
- **Mark every finding, exam lines first.** The exam ("Strength 5/5 and sensation intact in both legs; reflexes symmetric.") is the clearest clinical finding. Mark it under C9 as well as C6, with the clinician's history and the order's indication.
- **A coded condition counts; a symptom the patient reports doesn't** (Section 6).

### 5.6 Treatment change (C10, C15)

- **A plan that depends on the MRI counts; a plan that depends on something else doesn't.**
  - `MET`: "Discussed referral to spine surgery if imaging shows a compressive lesion." That is exactly what C10 asks.
  - `NOT_DOCUMENTED`: "If no improvement, would consider referral to spine surgery." It depends on the course, not on the MRI: `SUPPORTS`/`NOT_ENTAILED`.
- **Patient interest counts once the physician commits to act on it.**
  - `MET`: "Patient asks about an epidural injection; will discuss after imaging."
  - Interest the physician only records is `NEEDS_JUDGMENT`, with a note: "He is interested in an injection if the MRI shows a target." (open: Q13).
- **A diagnosis counts for C10.** "Concern for metastatic disease." is `MET`: the claim says "a diagnosis or treatment change".
- **An MRI that plans an injection's level counts.** "Referred to pain management to consider an epidural steroid injection; MRI needed to plan the injection level." An epidural steroid injection is taken as "other aggressive treatment" (open: Q14).
- **Findings that won't change the plan make C10 `NOT_MET`**: "Discussed that imaging findings would not change the treatment plan; patient still requests the study."
- **C15 has two halves**, and either one meets it.
  - *With a red flag*, the MRI isn't for uncomplicated disc disease: `MET`, citing the red-flag span ("Concern for metastatic disease.").
  - *Without a red flag*, the first half is refuted *(proposed)*, so C15 turns on the second: "She does not want surgery or injections under any circumstances." is `NOT_MET`. Which span, if any, to cite for the first half is open (Q15).

### 5.7 Prior imaging (C12, C13)

- **A chart silent on prior lumbar MRI makes C12 `NOT_DOCUMENTED`** (open: Q16). This was true of all 10 paper cases.
- **Earlier treatment that implies a workup isn't prior imaging.** "...prostate cancer treated with radiation in 2021..." leaves C12 `NOT_DOCUMENTED`.
- **C13 is `JUDGMENT`:** always `NEEDS_JUDGMENT`, with no note, and its spans still marked (Section 3).

### 5.8 What the paper cases don't cover

- a red flag on a case that also meets the conservative-care path;
- a prior lumbar MRI (C12 `NOT_MET`, and so C13);
- an order signed but undated, or signed by someone other than the treating physician.

The dev cases cover the first two; label them by the same rules.

### 5.9 Questions for the A7.1 rubric

Each needs the team's decision. The case where it came up is in brackets.

1. **Contradiction between a patient's report and the source record.** Does either one win, or is it always `NEEDS_JUDGMENT`? [PC-01, C2]
2. **Adding sentences up.** Can several spans, none decisive alone, together reach `MET` or `NOT_MET`? [PC-08, C2; PC-10, C4, where each item is denied in a different sentence] This also decides whether denials spread over a note can make up a whole-list denial.
3. **Clause quotes.** Is one clause of a list sentence ("no recent trauma") an acceptable span, or must it be the whole sentence? [PC-02]
4. **Near-complete denials.** Is a screen that denies 7 of 8 items still `NOT_DOCUMENTED`? Under the whole-list rule, a chart reaches `NOT_MET` on C5 and C6 almost only through a plain "no red flags". [PC-05]
5. **Saddle numbness.** Does denying it also deny perianal or perineal sensory loss? [PC-02]
6. **"no recent trauma".** Does "recent" leave older trauma open, and does a trauma denial cover minor trauma when osteoporosis is never mentioned? [PC-02, PC-05]
7. **"Potentially osteoporotic."** Defined by age, sex, a diagnosis or a scan? [PC-10]
8. **"Other nerve root compromise."** Does radicular pain or paresthesia with a normal exam count? [PC-01, PC-04, PC-08]
9. **Symptoms shorter than four weeks.** Do they refute C2 (`NOT_MET`), or is C2 `NOT_DOCUMENTED` when no care is mentioned? [PC-03]
10. **Ordering physician.** Is "the ordering physician" enough for "attending/treating", or must the chart say so? [all cases]
11. **Carried-forward negatives.** Do they count as current documentation? [PC-09]
12. **C9's reach.** Documented findings only, or findings that actually support the need? And does an unsigned order's indication count as clinician documentation? [PC-07, PC-04]
13. **Patient interest.** Does an option the patient raises count as "under consideration" by the physician? [PC-06, PC-08]
14. **Epidural steroid injection.** Is it "other aggressive treatment", given the example names a joint injection? [PC-02]
15. **C15's first half without a red flag.** What, if anything, is cited for it? [PC-07]
16. **Silence on prior imaging.** Is C12 `NOT_DOCUMENTED` when nothing mentions a prior MRI, or `MET` because a complete record lists none (D-027)? This changes outcomes: on tree v0, five of the paper cases ask for records only because of C12. [all cases]
17. **Quote extent.** May one quote run over two consecutive sentences, so that together they settle the leaf? Under "each quote on its own" (Q2), a longer quote can turn `NOT_ENTAILED` into `ENTAILED`. [PC-02, C2: "Attended 16 of 16 visits over eight weeks. Progress plateaued; pain unchanged at 7/10."]
18. **What counts as a red-flag screen.** If a screen refutes every red-flag leaf (Track A's reading of Q4), must it name the leaf's items at all, or cover history and exam both? [PC-01 and PC-04, C4: a screen that never mentions trauma; PC-03, C6: an exam with no history screen]
19. **C15 and a plan that doesn't wait on the MRI.** Is surgery "under consideration" for C15 when the plan depends on the course, not on the MRI? C10 says it isn't. [PC-04: "If no improvement, would consider referral to spine surgery."]

### 5.10 The second labeler's findings (PC-01 to PC-04)

Track A labeled PC-01 to PC-04 blind to this section and to the taxonomy, with rubric calls the policy steward made first. Of the 40 (case, leaf) units, 29 have the same status. Each difference is a finding for the rubric, not an error.

| Units | Track B | Track A | Finding |
|---|---|---|---|
| PC-01 C4, C5, C6; PC-02 C5, C6; PC-04 C4, C5, C6 | `NOT_DOCUMENTED` (partial denial) | `NOT_MET` (a documented screen) | **Q4.** The two readings of a partial screen. Track A's PC-01 and PC-04 C4 cite only `NOT_ENTAILED` quotes, which Section 3 refuses for `NOT_MET` (Q18) |
| PC-03 C6 | `NOT_DOCUMENTED` | `NOT_MET`, "Neurologic exam normal." `ENTAILED` | **Q18.** Whether an exam alone, with no history screen, refutes C6. Track A's note says it matters most here, where metastasis puts the cord at risk |
| PC-04 C15 | `NOT_DOCUMENTED` | `MET` ("If no improvement, would consider referral to spine surgery." `ENTAILED`) | **Q19.** Whether C15 needs the plan to wait on the MRI |
| PC-04 C10 | `NOT_DOCUMENTED` | `NOT_MET`, the same quote `REFUTES`/`NOT_ENTAILED` | **Silence is never `NOT_MET`** (5.1). The rubric draft's C10 block also gives `NOT_DOCUMENTED` here |

**Evidence differences, where the statuses agree:**
- **PC-01, C2.** Both sides of the contradiction are `CONTRADICTED` in Track A's labels and `ENTAILED` in Track B's. The guide says `ENTAILED` (5.1).
- **PC-02, C2.** Track A joins the PT summary's two sentences into one `ENTAILED` quote; Track B marks the first alone `NOT_ENTAILED` (Q17).
- **PC-02, C5 and C6; PC-04, C5 and C6.** Track A marks the screen and exam quotes `ENTAILED`, Track B `NOT_ENTAILED`. That follows from Q4.
- **C8 (all four).** Track A quotes the whole order, Track B the signature sentence (5.1, shortest passage).
- **C9.** Both cite clinician findings. Track A also cites the exam lines and the prior-treatment quotes, as 5.5 asks. Track B's labels left the exam lines under C6 only.

**Outcomes on tree v0.** The two labelers agree on PC-02, PC-03 and PC-04. On PC-01, Track A's labels escalate (the contradiction) and Track B's ask for records (red flags undocumented). Under Q4's whole-list rule, a contradiction case becomes a records request.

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
- 2026-10-31: Section 5 written from the Track B owner's paper-case labels, with 16 questions for A7.1. Track A's 4 paper cases weren't labeled yet, so Section 5 opens with a warning not to read it first.
- 2026-10-31: Track A labeled PC-01 to PC-04 blind to Section 5 and the taxonomy (B5.3's blind check). Their comparison with Track B's labels is Section 5.10: 29 of 40 units agree. The findings add five rules to 5.1 and questions Q17 to Q19.
- **The paper-case labels aren't fully blind.** The cases were written to cover the difficulty taxonomy, and the Track B owner, who labels them, owns that taxonomy. So a Track A member labels 4 of the cases **before reading the taxonomy**, and the date is recorded here before Section 5 is written.
- **Track C's labeler saw the validation manifests** (Oct 31, while tuning B0; D-033). Their labels on validation cases are flagged in the B7.2 report, and the datasheet says so.
- **Gold labelers know the template catalog.** All three review or build from it, so gold labelers know the catalog exists. The datasheet (B12.1) says so.
