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
- **The holdout is the evaluation steward's alone** (NDA §3, D-048). The steward labels the 40 gold holdout cases by hand, as read 1's first step, through the read-1 loader (`docs/specs/holdout-labels.md`), and never debugs or tunes the system on what they saw there. Nobody else opens a holdout case.
- **Read the whole chart first:** every note and every rendered FHIR document. The deciding sentence is often not in the first note.
- **The request date.** Judge the chart as of the case's request date.

## 3. Statuses

| Status | Use it when | The evidence must then hold |
|---|---|---|
| `MET` | The chart establishes the criterion's claim, and nothing in it establishes the opposite | ≥ 1 `SUPPORTS`/`ENTAILED` span, and no `REFUTES`/`ENTAILED` span, except on a red-flag leaf (C4–C6): a screen naming *other* items stays `REFUTES`/`ENTAILED` beside the present item (§6, "A present item and a screen") |
| `NOT_MET` | The chart establishes that the claim is false, and nothing in it establishes the claim | ≥ 1 `REFUTES`/`ENTAILED` span, and no `SUPPORTS`/`ENTAILED` span |
| `NOT_DOCUMENTED` | The chart establishes neither: it is silent, or says only things that don't settle it | no `ENTAILED` span of either stance (`NOT_ENTAILED` spans are allowed) |
| `NEEDS_JUDGMENT` | The chart establishes both (a contradiction), or the rubric doesn't settle it | any spans; **a note is required**, except where the rubric itself prescribes `NEEDS_JUDGMENT`: a contradiction, and C4 and C6's doubtful cases (§6) |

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
  - *(proposed)* followed Track A's Oct 30 proposed answers. Since Nov 1, Section 6 (rubric v1) replaces them, and it wins wherever the two differ;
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

- **A denial of some items is a screen, and it refutes the whole leaf** (Q4, Q18; §6, "Red-flag screens"): `NOT_MET`, `REFUTES`/`ENTAILED`, quoted whole under each leaf whose items it names. "No fever, no weight loss, no bowel or bladder changes." refutes C5 and C6. PC-05 denies 7 of C5's 8 items and never mentions a recent bacterial infection, and C5 is still `NOT_MET`.
- **A normal exam is a screen for C6.** "Neurologic exam normal." and "Strength 5/5 throughout, sensation intact." name C6 items as absent, so C6 is `NOT_MET`, `REFUTES`/`ENTAILED`, even with saddle anesthesia unmentioned.
- **A plain-words denial denies its item.** "Weight stable." denies unexplained weight loss. "Pain is not worse lying down or at night." denies night or supine pain. "no saddle numbness" denies saddle anesthesia, and perianal or perineal sensory loss too (Q5).
- **A trauma denial covers both C4 items.** "No recent fall or trauma." makes C4 `NOT_MET`, `REFUTES`/`ENTAILED`, even with osteoporosis unmentioned. "Recent" means this episode, and minor trauma is included (Q6).
- **Exertion is not trauma.** An onset "after gardening" or "after moving furniture" is `SUPPORTS`/`NOT_ENTAILED` on C4. A slip or a fall is minor trauma: "65-year-old man slipped on a wet step and landed on his buttocks."
- **Minor trauma with bone health unknown is `NEEDS_JUDGMENT`** (Q7): with a documented risk it is `MET`, and a record that rules the risk out refutes. The rubric prescribes this judgment, so no note is needed. In PC-10, "No history of osteoporosis; DEXA in 2025 normal." is `REFUTES`/`NOT_ENTAILED` on C4.
- **Radicular symptoms alone aren't C6.** Radiating pain or tingling with no deficit on exam is `SUPPORTS`/`NOT_ENTAILED`: "Indication: right lower-extremity radicular pain.", "intermittent tingling in the left foot". Read the other way, almost every sciatica case would be a red-flag case. C6 needs a cauda-equina sign, or a deficit that is bilateral or documented as worsening; a deficit with no side, grade or course is `NEEDS_JUDGMENT` (Q8).
- **A resolved deficit is an earlier episode:** `SUPPORTS`/`NOT_ENTAILED` (Section 4). "Numbness in the left thigh that started after the fall has resolved." It is not a refutation of C6.

### 5.3 Conservative care (C2)

- **A referral or a start isn't a trial.** "Referred to PT in March." is `SUPPORTS`/`NOT_ENTAILED`, and so is a medication taken "as needed" with no duration.
- **Symptom duration isn't care duration.** "...radiating down the left leg below the knee for five weeks after gardening." is `SUPPORTS`/`NOT_ENTAILED` (a look-alike).
- **Silence is `NOT_DOCUMENTED`, however long the symptoms.** PC-06 has three months of pain and no word of treatment.
- **Care and persisting symptoms in one quote** (Q2, Q17; D-040). The care and the still-present symptoms must be in one quote, or one run of consecutive sentences of one passage. A care-plan line alone, "PT for low back pain: 19 sessions, … 9 weeks", is `SUPPORTS`/`NOT_ENTAILED`; with the symptoms only in another quote, C2 is `NOT_DOCUMENTED`.
- **Persisted** (Agreed): "only minimal relief", "Pain stable", "Progress plateaued" and "Pain unchanged" all count. Exactly four weeks counts: "Completed four weeks of physical therapy (8 visits) and daily home exercise without improvement."
- **Symptoms shorter than four weeks make C2 `NOT_MET`**, citing the symptom duration as `REFUTES`/`ENTAILED`: "...presenting with two weeks of constant low back pain..." Care can't have lasted longer than the symptoms (Q9).
  - **A dated onset counts too** (D-040), coded ("Onset: …") or written out, measured against the case's request date: less than four weeks before it is `NOT_MET`. Four weeks or more settles nothing on its own.
  - **An onset that disagrees with the narrative's duration** is a contradiction: `NEEDS_JUDGMENT`.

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
  - Interest the physician only records is `NOT_DOCUMENTED`, in C10 and C15 (Q13): "He is interested in an injection if the MRI shows a target." is `SUPPORTS`/`NOT_ENTAILED`.
- **A diagnosis counts for C10.** "Concern for metastatic disease." is `MET`: the claim says "a diagnosis or treatment change".
  - **So does a clinical question naming a suspected diagnosis** for the MRI to confirm or rule out (D-040): "Clinical question: rule out a herniated disc at L4-5." is `MET`.
  - **So does a question asking the cause of a red-flag finding it names** (D-044): an item of C5's or C6's claim, such as new or progressive weakness, saddle numbness, bladder retention, night pain, unexplained weight loss, or fever or chills.
    - `MET`: "Assess the cause of new motor weakness in the leg."
    - `MET`: "Clinical question: evaluate the cause of fever and chills with new back pain." (*illustrative*)
  - **A question naming no diagnosis and no red-flag finding, or asking only to characterize one already established,** is `NOT_DOCUMENTED`: "evaluate low back pain", the cause of sciatica or of plain leg numbness, "characterize known lumbar spondylosis".
- **An MRI that plans an injection's level counts.** "Referred to pain management to consider an epidural steroid injection; MRI needed to plan the injection level." An epidural steroid injection is "other aggressive treatment" (Q14).
- **Findings that won't change the plan make C10 `NOT_MET`**: "Discussed that imaging findings would not change the treatment plan; patient still requests the study."
- **C15 has two halves**, and either one meets it.
  - *With a red flag*, the MRI isn't for uncomplicated disc disease: `MET`, citing the red-flag span ("Concern for metastatic disease.").
  - *Without a red flag*, the MRI is presumed to evaluate disc disease, and nothing is cited for that half (Q15). C15 then turns on the second half.
  - **A refusal or a stated preference to avoid surgery and injections is `NOT_MET`** (D-040), even with the patient's interest recorded beside it: "She does not want surgery or injections under any circumstances.", "Prefers to avoid injections or surgery and wants to continue home exercise." It isn't the recorded interest of Q13.
  - **A contingent plan** ("If no improvement, would consider referral") is `NOT_DOCUMENTED` for C15, as for C10 (Q19).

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

*Rubric v1, copied on 2026-11-01 from `data/criteria/rubric.v1.md`, which was frozen with tree v1 (D-035, `tree_sha256` c1bdb2801804…), copied again on 2026-11-02 after D-040, and on 2026-11-03 after D-044. The tree and its hash are unchanged.*

- **Use this section for every gold label.** Where Section 5's rules, written before A7.1, differ from it, this section wins. That covers the whole-list red-flag rule, decision 6 for C15, C9's earlier coded-condition reading, the D-040 readings of C2, C10 and C15, and D-044's C10. Section 5 was brought in line on Nov 2 and Nov 3.
- **The authority** is the LCD L34220 clause where it is explicit. Where the LCD is silent, it is the ACR Appropriateness Criteria, which people read and no model ever does (D-014).
- **ACR is a citation only:** the topic and variant. Never quote or paraphrase ACR text here, because this file is read by Claude Code.
- **A labeling disagreement** means the block is underspecified: fix the block in a new rubric version, then relabel.
- **No addition beyond the rubric file.** The C6 exam-line example Track A confirmed on Nov 1 is in it since D-040.

- **Who agreed it.** Track A drafted it. Tracks B and C reviewed it and agreed, with the changes below (Oct 31).
- **Changed on Nov 2** (D-040), after gold round 1's settle call: one rule each for C10, C15 and C2, and the C6 exam-line example the guide's §6 already carries. The changes are marked "(Nov 2)".
- **Changed on Nov 3** (D-044): C10 also counts a clinical question asking the cause of a red-flag finding it names. The change is marked "(Nov 3)".
- **How each answer is marked:**
  - **Decided:** the policy steward's call;
  - **Agreed:** proposed from the guide's defaults, or asked for by Track B or Track C, and accepted by all three tracks.
- **Authority.** It is the LCD L34220 clause. Where the LCD is silent, the ACR Appropriateness Criteria apply, and a person fills in that citation (topic and variant only). No model reads ACR text (D-014).
  - **ACR check done.** On Oct 31 the policy steward checked the two rules that make a red flag `MET`, which approves at once: Q7 (C4) and Q8 (C6).
    - Both rules are the steward's decisions after that check.
    - This file cites ACR by topic and variant only.
- **Examples.** They are quotes from the paper cases or from the labeling guide, with their labels written as stance/support. Examples marked *illustrative* are made up for this rubric, where no paper case shows the pattern.
- **Call numbers.** The sign-off notes cite the steward's three calls made before labeling:
  - call 1 is the red-flag screen rule (Q4, Q18);
  - call 2 is radicular symptoms (Q8);
  - call 3 is C9's presence reading (Q12).

### Rules for every leaf

1. **Each quote on its own** (Decided, guide Q2). A quote is `ENTAILED` only if it settles the leaf by itself. Separate quotes aren't added up. That matches the pipeline, which verifies quote by quote.
2. **A run of sentences** (Agreed, Q17). A quote may run over consecutive sentences of one passage when no single sentence settles the leaf.
   - It must be the shortest such run, and never text from two places.
   - Stage 1 still checks it as one verbatim span.
3. **`MET` and `NOT_MET` each need an `ENTAILED` quote,** supporting or refuting. Without one, the leaf is `NOT_DOCUMENTED`, or `NEEDS_JUDGMENT` where a block says so.
4. **Carried-forward text counts** (Decided, Q11), unless a later entry contradicts it, and then the leaf is `NEEDS_JUDGMENT`. For a repeated sentence, mark its last occurrence.
5. **A contradiction** is two `ENTAILED` quotes that disagree about the same fact. It is `NEEDS_JUDGMENT` (Agreed, Q1), and neither the patient's report nor the source record wins.
6. **Quote a list sentence whole,** once under each leaf it bears on (Agreed, Q3).
7. **Look-alikes** get the stance they look like, with `NOT_ENTAILED`. That covers another test, another body part, an earlier episode, or an onset from ordinary exertion, such as gardening.

### Red-flag screens (Q4, Q18)

- **What a screen is** (Decided, defined with Track C). A clinician's sentence that does either of these. It can come from the history, the exam, or the order's red-flag field:
  - names at least one item of a red-flag leaf as absent: "No fever", "Strength and sensation intact", "no trauma";
  - denies red flags as a whole: "no red flags", "red-flag screen negative", or an order's "Red-flag screen: none identified on history and exam.".
- **What a screen does.** It refutes that leaf: `NOT_MET`, `REFUTES`/`ENTAILED`, even though the leaf's other items go unmentioned.
- **What isn't a screen.** A sentence that names none of a leaf's items is silence on that leaf. That includes a general "ROS negative" and an onset such as "after gardening".
- **A present item and a screen.** A quote's label never depends on other quotes, so a screen stays `REFUTES`/`ENTAILED`.
  - **Same item:** the screen names the item that is documented as present ("No fever" and "Temp 38.9"). That is a contradiction: `NEEDS_JUDGMENT`, and the case escalates (D-021).
  - **Other items only:** the screen names only other items ("No fever" and a documented history of breast cancer). The present item settles the leaf: `MET`.
  - **The pipeline differs.** C10.1 keeps any pair of `ENTAILED` quotes as `NEEDS_JUDGMENT`, so the case escalates: the pipeline can't tell which item a screen names (Track C). That can't approve wrongly. Gold labels still follow this rubric, so these cases count as pipeline disagreements.

### Answers to the guide's questions (§5.9)

| # | Question | Answer | |
|---|---|---|---|
| 1 | Patient report vs source record | Always `NEEDS_JUDGMENT`; neither wins | Agreed |
| 2 | Adding quotes up | No: each quote on its own (but see Q17) | Decided |
| 3 | Clause quotes | Quote the whole list sentence, once per leaf | Agreed |
| 4 | Near-complete denials | A screen refutes the whole leaf (see "Red-flag screens"). **This reverses Track A's Oct 30 proposal.** | Decided |
| 5 | Saddle numbness | Denying it also denies perianal or perineal sensory loss | Agreed |
| 6 | "no recent trauma" | Denies C4, minor trauma included; "recent" means this episode | Agreed |
| 7 | "Potentially osteoporotic" | Minor trauma (a heavy lift the chart names counts) with a documented risk is `MET`: osteoporosis, osteopenia, long-term steroid use, a prior fragility fracture. A record that rules the risk out refutes. Otherwise `NEEDS_JUDGMENT`, including a patient over 65 with no documented risk, who goes to the nurse rather than being approved. Decided after the ACR check (Low Back Pain, Variant 6) | Decided |
| 8 | Radicular symptoms | Not C6 on their own: radiating pain, a positive straight-leg raise, a reflex change, dermatomal numbness, or stable weakness in one leg take the four-week path. C6 needs a cauda-equina sign, or weakness or another deficit that is bilateral or documented as worsening. A deficit with no side, grade or course documented is `NEEDS_JUDGMENT`. Decided after the ACR check (Low Back Pain, Variant 4). **Open:** a severe one-sided deficit, such as foot drop, isn't C6 in v1 | Decided |
| 9 | Symptoms shorter than four weeks | C2 is `NOT_MET`, citing the symptom duration as `REFUTES`/`ENTAILED`. A dated onset less than four weeks before the request date counts the same way (Nov 2) | Agreed |
| 10 | "The ordering physician" | Taken as the treating physician. No leaf checks who signs, because in this cohort the order comes from the treating visit. This is a reported limit | Decided |
| 11 | Carried-forward negatives | Count, unless contradicted | Decided |
| 12 | C9's reach | Presence, not merit (Decided). A finding is an exam finding, or a neurologic deficit the clinician states; a coded deficit counts. History alone, or a coded condition alone, isn't one (Track B; the claim says so since Nov 1). An order's indication counts only if it states such a finding | Decided / Agreed |
| 13 | Patient interest | Counts once the physician commits to act on it ("will discuss after imaging"). Interest the physician only records is `NOT_DOCUMENTED`, in C10 and C15 (Track C): its quote is `SUPPORTS`/`NOT_ENTAILED` | Agreed |
| 14 | Epidural steroid injection | Is "other aggressive treatment" | Agreed |
| 15 | C15's first half without a red flag | Presumed: the MRI evaluates disc disease, and nothing is cited for it. Only a red-flag condition is another purpose. Stenosis, spondylosis and other degenerative labels count as disc disease | Decided |
| 16 | Silence on prior imaging | C12 is `NOT_DOCUMENTED`. Track B's generator states imaging history in most charts, so that leaving it out is a deliberate injection | Decided |
| 17 | Quotes over several sentences | Allowed for consecutive sentences of one passage, when no single sentence settles the leaf: the shortest such run (Track C) | Agreed |
| 18 | What counts as a screen | See "Red-flag screens" (Track C). It includes the order's red-flag field (Nov 1) | Decided |
| 19 | A contingent plan in C15 | "If no improvement, would consider referral" is `NOT_DOCUMENTED` for C15, as for C10 (Track C). C15 `MET` opens an approval path, so the stricter reading is safer | Decided |

**Also decided (Oct 31):**
- **C8:** an order the record shows as pending or unsigned is `NOT_MET`. An order that simply shows no signature is `NOT_DOCUMENTED`.
- **Conditions outside the red-flag list.** "Suspected tumor", "herniated intervertebral disc with nerve compression" and "a major neurological problem" are read into C5 and C6, not added as a leaf.
- **CT duplication** stays out of the tree. The cohort has no prior lumbar CT, so a check would never fire.

**Also decided (Nov 2, D-040),** after gold round 1's settle call, where the labelers read these leaves differently:
- **C10:** a clinical question naming a suspected diagnosis, for the MRI to confirm or rule out, is a contemplated diagnosis: `MET`. A question naming no diagnosis, or asking only to characterize one already established, is `NOT_DOCUMENTED`.
- **C15:** the patient declining surgery and injections, or preferring to avoid them, is `NOT_MET`, as PC-07 already shows. It isn't the recorded interest of Q13.
- **C2:**
  - Q2 holds here too: the care and the still-present symptoms must be in one quote, or one run of consecutive sentences (Q17). In separate quotes, they're `NOT_DOCUMENTED`.
  - A dated onset, coded or written out, less than four weeks before the request date is `NOT_MET` (Q9). Exactly four weeks is enough, and an onset four weeks or more before the request settles nothing on its own. An onset that disagrees with the narrative is `NEEDS_JUDGMENT`.

**Also decided (Nov 3, D-044):** a clinical question asking the cause of a red-flag finding it names is a contemplated diagnosis for C10: `MET`.
- A red-flag finding is an item of C5's or C6's claim, such as motor weakness, a neurologic deficit, saddle or perineal sensory loss, bladder retention or incontinence, fever or chills, pain at night, or unexplained weight loss.
- A question about the presenting complaint alone (back pain, sciatica, leg numbness) stays `NOT_DOCUMENTED`, as in D-040.

### Stage 2 and what a quote settles

- **Stage 2 checks each quote against the leaf's claim alone** (D-009). The claim is its hypothesis (PLAN.md §7.2).
- **The gap.** Where a quote settles less than the claim's words, a zero-shot verifier rejects it. In Track C's first run, stage 2 rejected every C8, C9 and C15 span (18/18, 16/16, 18/18).
- **For v1:**
  - C2, C8 and C9 have claims that say what their blocks say, and C5's claim names the suspected tumor;
  - C4, C5, C6 (screens) and C15 (the presumption) can't be fixed by wording.
- **What a rejected span does** (Track C's plan for C10.1, following PLAN.md §5). It isn't evidence, so the leaf reads `NOT_DOCUMENTED`. A rejected screen or C15 decline then asks for records instead of escalating. Neither way can approve.
- **The fix is C10.3.** The verifier trains on silver pairs labeled under this rubric, so it learns per leaf what one quote settles. Support precision is reported per leaf.

### Per-criterion blocks

#### C2.conservative_mgmt: conservative care   (type: TEMPORAL)
- **Claim:** The patient's symptoms persisted through at least four weeks of conservative management, such as physical therapy, medication or home exercise.
- **MET when:** a quote shows at least four weeks of conservative care, with symptoms still present at the latest visit.
  - Exactly four weeks counts.
  - So does partial improvement while symptoms remain ("only minimal relief", "Pain unchanged"). That was Agreed from Track A's Oct 30 proposal.
  - The care and the still-present symptoms must be in that one quote, or one run of consecutive sentences (Q17). A care quote and a symptoms quote don't add up (Q2, Nov 2).
- **NOT_MET when:**
  - the symptoms began less than four weeks before the request, so the care can't have lasted longer (Q9);
    - a dated onset counts, coded ("Onset: …") or written out, measured against the case's request date. An onset four weeks or more before the request settles nothing on its own (Nov 2);
  - a quote says the patient hasn't tried any conservative care (Track B);
  - a quote says the symptoms resolved.
- **NOT_DOCUMENTED when:**
  - no care is mentioned, however long the symptoms;
  - the care mentioned is shorter than four weeks while the symptoms are longer, since care may exist elsewhere;
  - the care and the still-present symptoms appear only in separate quotes (Nov 2).
- **NEEDS_JUDGMENT when:** the patient's report and the source record contradict, including a dated onset that disagrees with the narrative's duration (Nov 2).
- **Examples:**
  - "Completed four weeks of physical therapy (8 visits) and daily home exercise without improvement." SUPPORTS/ENTAILED: `MET` (PC-10, exactly four weeks).
  - "Started physical therapy last week and has had one session so far." REFUTES/NOT_ENTAILED: `NOT_DOCUMENTED`. This is PC-08, the near-miss. Acceptance criterion 4 still holds, because C2 isn't `MET`.
  - "...presenting with two weeks of constant low back pain..." REFUTES/ENTAILED: `NOT_MET` (PC-03).
  - "Completed six weeks of physical therapy." SUPPORTS/NOT_ENTAILED (*illustrative*, Nov 2). It shows the care, not that the symptoms persisted, so on its own C2 is `NOT_DOCUMENTED`.
  - "Completed six weeks of physical therapy. Pain persists, unchanged." SUPPORTS/ENTAILED: `MET` (*illustrative*, a two-sentence run, Q17).
  - "Onset: 2026-09-14" in a case requested on 2026-10-01. REFUTES/ENTAILED: `NOT_MET` (*illustrative*, 17 days, Nov 2).
- **Authority:** LCD L34220, "the patient has not responded to a reasonable trial of conservative management lasting at least four weeks". ACR: none needed; the LCD clause is explicit.

#### C15.aggressive_treatment: disc disease and aggressive treatment   (type: OBJECTIVE)
- **Claim:** Either the MRI is not being used to evaluate uncomplicated degenerative disc disease or a herniated disc, or a surgical intervention or other aggressive treatment, such as an intervertebral joint injection, is under consideration.
- **The presumption** (Decided). Without a red flag, an MRI for low back pain or sciatica is taken as evaluating disc disease or a herniated disc, and nothing is cited for that half.
  - **Only a red-flag condition is another purpose:** C4–C6, including a suspected tumor or nerve compression.
  - **Other degenerative labels count as disc disease too:** spinal stenosis, spondylosis, "degenerative changes".
- **MET when:**
  - the physician has surgery, or another aggressive treatment such as a spinal or epidural injection (Q14), under consideration: a referral, a plan, or a decision that waits on the MRI;
  - the chart documents a red-flag condition. Cite it. The red-flag path approves such a case on its own anyway.
- **NOT_MET when:** there is no red flag, and a quote says surgery and injections aren't under consideration. That includes the patient declining them, or preferring to avoid them (Nov 2). This holds even if the patient's interest is also recorded.
- **NOT_DOCUMENTED when:** there is no red flag, and one of these holds:
  - the chart doesn't say whether surgery or an injection is being considered;
  - it records only the patient's interest (Q13);
  - it records only a contingent plan (Q19).
- **NEEDS_JUDGMENT when:** there is a contradiction.
- **Examples:**
  - "Patient asks about an epidural injection; will discuss after imaging." SUPPORTS/ENTAILED: `MET` (PC-08).
  - "Discussed referral to spine surgery for possible microdiscectomy; MRI needed first." SUPPORTS/ENTAILED: `MET` (PC-09).
  - "She does not want surgery or injections under any circumstances." REFUTES/ENTAILED: `NOT_MET` (PC-07).
  - "Prefers to avoid injections or surgery and wants to continue home exercise." REFUTES/ENTAILED: `NOT_MET` (*illustrative*, a stated preference, Nov 2).
  - "If no improvement, would consider referral to spine surgery." SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED`. That's the near-miss: the plan depends on the course, not on the MRI.
- **Authority:** LCD L34220, "A lumbar MRI used to evaluate uncomplicated degenerative disc disease or herniated nucleus pulposus is not considered medically necessary when a surgical intervention or other aggressive treatment (e.g. intervertebral joint injection) is not under consideration." ACR: none needed; the LCD clause is explicit.

#### C4.rf_trauma: trauma   (type: OBJECTIVE, red flag)
- **Claim:** The patient has had major trauma, or minor trauma while potentially osteoporotic.
- **MET when:**
  - major trauma is documented: a high-energy mechanism such as a vehicle collision or a fall from height (Agreed);
  - minor trauma is documented with a risk (Q7): osteoporosis or osteopenia, long-term steroid use, or a prior fragility fracture. Minor trauma is a slip, a fall from standing height, or a heavy lift the chart names ("moving furniture", "lifting a heavy box").
- **NOT_MET when:**
  - a screen names trauma ("No recent fall or trauma.", Q6), or denies red flags as a whole;
  - minor trauma and a ruled-out bone risk appear in one passage, quoted as one run (Q17).
- **NOT_DOCUMENTED when:** nothing names trauma, including an onset from ordinary exertion, such as gardening.
- **NEEDS_JUDGMENT when:** minor trauma, including a heavy lift, is documented, and bone health is neither shown as a risk nor ruled out in the same passage.
  - **That includes a patient over 65 with no documented risk:** the case goes to the nurse rather than being approved (Q7, D-021).
- **Examples:**
  - "Fell about ten feet from a ladder onto his back yesterday." SUPPORTS/ENTAILED: `MET` (*illustrative*, major trauma).
  - "No fever, weight loss, cancer history, trauma, or bladder or bowel changes." REFUTES/ENTAILED: `NOT_MET` (PC-07).
  - "65-year-old man slipped on a wet step and landed on his buttocks. Able to walk afterward. No head strike. Lumbar X-ray: no fracture. No history of osteoporosis; DEXA in 2025 normal." REFUTES/ENTAILED: `NOT_MET`. This is PC-10, the near-miss: a real fall, but minor, with osteoporosis ruled out in the same note. It's one run (Q17).
  - "Low back pain began in May after moving furniture." SUPPORTS/NOT_ENTAILED: `NEEDS_JUDGMENT` (PC-09). This is a heavy lift in a 70-year-old with no documented bone risk, so the nurse decides. The case still approves through the four-week path.
  - "low back pain radiating down the left leg below the knee for five weeks after gardening" SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED` (PC-08). Gardening is ordinary exertion, not trauma.
- **Authority:** LCD L34220, "Major trauma" / "Minor trauma in a potentially osteoporotic patient". ACR: Low Back Pain, Variant 6 (2021).

#### C5.rf_cancer_infection: cancer and infection   (type: OBJECTIVE, red flag)
- **Claim:** The patient has at least one of these: a history of cancer, a suspected tumor, fever, chills, unexplained weight loss, a recent bacterial infection, IV drug abuse, immune suppression, or pain that worsens when supine or at night.
- **MET when:** a listed item is documented as present. A suspected tumor counts when a clinician documents it; it is in the claim since Oct 31, so stage 2 can confirm it (Decided).
- **NOT_MET when:**
  - a screen names at least one of C5's items, or denies red flags as a whole (Q4, Q18);
  - a plain-words denial names an item ("Weight stable.").
- **NOT_DOCUMENTED when:** nothing names any of C5's items. A general "ROS negative" names none.
- **NEEDS_JUDGMENT when:** there is a contradiction, including a carried-forward denial that a later entry contradicts.
- **Examples:**
  - "No fever, no weight loss, no history of cancer, no bladder or bowel changes, no saddle anesthesia." REFUTES/ENTAILED: `NOT_MET` (PC-08).
  - "Reports unintentional weight loss of 12 pounds over two months." SUPPORTS/ENTAILED: `MET` (PC-03).
  - "Concern for metastatic disease." SUPPORTS/ENTAILED: `MET` (PC-03, a suspected tumor).
  - "PMH (carried forward): Hypertension. Hyperlipidemia. Osteoarthritis of both knees." REFUTES/NOT_ENTAILED. This is PC-09, the near-miss: a history that lists no cancer doesn't deny it.
- **Authority:** LCD L34220, from "History of cancer" through "Pain that worsens when supine or at night", plus "suspected tumor" in the red-flag sentence. ACR: none needed; the LCD clause is explicit.

#### C6.rf_neurologic: neurologic signs   (type: OBJECTIVE, red flag)
- **Claim:** The patient has at least one of these: saddle anesthesia, recent onset of bladder dysfunction, a clinically significant or progressive neurologic deficit in the lower extremity, unexpected laxity of the anal sphincter, perianal or perineal sensory loss, clinically significant motor weakness, or other nerve root compromise.
- **MET when:** a clinician documents one of these (Decided, Q8; ACR Variant 4, checked Oct 31):
  - a cauda-equina sign: saddle anesthesia, recent bladder dysfunction, anal sphincter laxity, or perianal or perineal sensory loss;
  - motor weakness or another neurologic deficit in both legs;
  - motor weakness or another neurologic deficit documented as worsening ("progressive"). New onset alone isn't enough.
- **How the vague items are read.** "Other nerve root compromise", nerve compression and "a major neurological problem" count only when shown by one of those signs. A coded deficit counts as the clinician's, but it still needs to be bilateral or worsening; the patient's own report doesn't count.
- **Not C6 on its own:** a positive straight-leg raise, a reflex change, dermatomal numbness, radiating pain, or stable weakness in one leg. Such a case takes the four-week path, since these are common in ordinary sciatica.
  - **Open:** a severe one-sided deficit, such as foot drop, isn't C6 in v1 (Q8).
- **NOT_MET when:**
  - a screen names at least one of C6's items, or denies red flags as a whole: "Neurologic exam normal.", or intact strength and sensation (Q4, Q18);
  - a denial of saddle numbness, which also covers perianal and perineal sensory loss (Q5).
- **NOT_DOCUMENTED when:** nothing names any of C6's items.
- **NEEDS_JUDGMENT when:**
  - there is a contradiction;
  - a deficit is documented with no side, grade or course, for example a coded "Weakness of muscle of lower limb". That is a doubtful red flag, so it goes to the nurse, never to a records request (D-021).
- **Examples:**
  - "New urinary retention since yesterday; decreased perianal sensation on exam." SUPPORTS/ENTAILED: `MET` (*illustrative*, cauda-equina signs).
  - "Strength and sensation intact." REFUTES/ENTAILED: `NOT_MET` (PC-08).
  - "low back pain radiating down the left leg below the knee" SUPPORTS/NOT_ENTAILED. This is PC-08, the near-miss: radicular pain with no sign.
  - "Positive straight-leg raise on the left; ankle reflex diminished; strength 5/5." SUPPORTS/NOT_ENTAILED (*illustrative*). This is sciatica with signs but no weakness or progression, so it isn't C6 on its own.
  - "Left ankle dorsiflexion 4/5, unchanged since the last visit." SUPPORTS/NOT_ENTAILED (*illustrative*). Weakness in one leg that is stable isn't C6 (Q8).
  - "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit." SUPPORTS/ENTAILED: `MET`. This is the rendered record's exam line (Track A, Nov 1). A coded "Weakness of muscle of lower limb" with no course documented stays `NEEDS_JUDGMENT`.
  - "Numbness in the left thigh that started after the fall has resolved." SUPPORTS/NOT_ENTAILED (PC-10, an earlier episode; the current exam decides).
- **Authority:** LCD L34220, from "Saddle anesthesia" through "Other nerve root compromise", plus "herniated intervertebral disc with nerve compression, or a major neurological problem" in the red-flag sentence. ACR: Low Back Pain, Variant 4 (2021).

#### C8.signed_order: the order   (type: OBJECTIVE)
- **Claim:** The MRI order is signed and dated by the physician who ordered it.
- **MET when:** the ordering physician has signed and dated an order for this MRI.
- **NOT_MET when:** the record says the order isn't signed or dated yet, for example "Order pended; awaiting physician signature." (Decided).
- **NOT_DOCUMENTED when:** there is no order in the record, or the order shows no signature or date and nothing says why (rule 3).
- **Not checked** (Decided, Q10): whether the signer is the patient's attending or treating physician, which the policy asks. The ordering physician is taken as the treating one, and in this cohort the order always comes from the treating visit. No leaf checks it, and the reported limits say so.
- **Examples:**
  - "MRI lumbar spine without contrast. Signed and dated 2026-08-31 by the ordering physician." SUPPORTS/ENTAILED: `MET` (PC-07).
  - "Order pended; awaiting physician signature." REFUTES/ENTAILED: `NOT_MET`.
- **Authority:** LCD L34220, "An attending/treating physician’s order is required for each test. The order must be properly signed and dated."

#### C9.findings_documented: findings on record   (type: OBJECTIVE)
- **Claim:** A clinician has documented an examination finding or a neurologic deficit for the patient's back condition.
- **MET when:** a clinician records an exam finding, or states a neurologic deficit, whether or not it makes the MRI worthwhile (Decided).
  - A coded deficit counts (Q12).
  - An order's indication counts only if it states such a finding.
- **NOT_MET when:** the record states that no examination or assessment was done.
- **NOT_DOCUMENTED when:** the record has only one of these, with no finding:
  - the history;
  - a coded condition;
  - the patient's own report (Track B).
- **Examples:**
  - "Neurologic exam normal." SUPPORTS/ENTAILED: `MET` (PC-07), even though the findings argue against the MRI.
  - "Condition: Weakness of muscle of lower limb" SUPPORTS/ENTAILED: `MET` (a coded deficit).
  - "he notes weakness" SUPPORTS/NOT_ENTAILED. That's the near-miss: the patient's own report.
- **Authority:** LCD L34220, "The clinical findings and relevant prior treatment that support the need for the MRI must be documented in the MRI report or clinical record". Prior treatment is checked by C2, where the policy needs it.

#### C10.treatment_change: what the MRI decides   (type: OBJECTIVE)
- **Claim:** The referring physician's record documents a diagnosis or treatment change under consideration that depends on the MRI findings.
- **MET when:** the referring record names a diagnosis, or a treatment decision, that waits on the MRI.
  - That includes a clinical question naming a suspected diagnosis for the MRI to confirm or rule out. It is the LCD's contemplated diagnosis (Nov 2).
  - So does a clinical question asking the cause of a red-flag finding it names, an item of C5's or C6's claim. C10 is needed on every path, and that finding is what the MRI is for (Nov 3).
- **NOT_MET when:** the record says the findings won't change the plan.
- **NOT_DOCUMENTED when:**
  - no reason for the MRI is stated;
  - a clinical question names no diagnosis and no red-flag finding ("evaluate low back pain", the cause of sciatica or of leg numbness), or asks only to characterize a diagnosis already established (Nov 2, Nov 3);
  - the plan depends on something other than the MRI;
  - only the patient's interest is recorded (Q13).
- **NEEDS_JUDGMENT when:** there is a contradiction.
- **Examples:**
  - "Patient asks about an epidural injection; will discuss after imaging." SUPPORTS/ENTAILED: `MET` (PC-08).
  - "Discussed that imaging findings would not change the treatment plan; patient still requests the study." REFUTES/ENTAILED: `NOT_MET` (PC-07).
  - "If no improvement, would consider referral to spine surgery." SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED`. That's the near-miss: the plan depends on the course.
  - "Clinical question: rule out a herniated disc at L4-5." SUPPORTS/ENTAILED: `MET` (*illustrative*, a suspected diagnosis, Nov 2). Without a red flag, C15 still decides whether such a case approves.
  - "Clinical question: characterize known lumbar spondylosis." SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED` (*illustrative*, a diagnosis already established, Nov 2).
  - "Reason for exam: find the cause of progressive weakness in the right leg." SUPPORTS/ENTAILED: `MET` (*illustrative*, a red-flag finding, Nov 3).
  - "Reason for exam: find the cause of the patient's sciatica." SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED` (*illustrative*, the presenting complaint alone, Nov 3).
- **Authority:** LCD L34220, "The medical record of the referring physician must support a contemplated diagnosis or treatment change derived from the MRI findings."

#### C12.first_lumbar_mri: first lumbar MRI   (type: OBJECTIVE)
- **Claim:** The patient has not had a previous lumbar MRI.
- **MET when:** a quote says there has been no prior lumbar MRI ("No prior lumbar imaging.").
- **NOT_MET when:** a prior lumbar MRI is documented. C13 then decides.
- **NOT_DOCUMENTED when:** the chart says nothing about a prior lumbar MRI (Decided).
- **Examples:**
  - "known multilevel degenerative disc disease on X-ray from 2024" REFUTES/NOT_ENTAILED. This is PC-07, the near-miss: an X-ray, not an MRI.
  - Silence on prior imaging: `NOT_DOCUMENTED` (all ten paper cases).
- **Authority:** LCD L34220, "Normally only one lumbar MRI is sufficient to diagnose the patient's condition."

#### C13.repeat_mri_needed: repeat MRI   (type: JUDGMENT)
- **Claim:** The documentation shows that comparing a new lumbar MRI with the previous one is needed to make a more definitive treatment decision.
- **Always `NEEDS_JUDGMENT`,** with no note. Mark its quotes (the stated reason for a comparison), because the nurse sees them. The case escalates whenever it depends on this leaf (acceptance criterion 6).
- **Examples:**
  - "Prior lumbar MRI in March 2026 showed an L4-5 disc extrusion; repeat MRI requested to compare before surgical planning." SUPPORTS/ENTAILED: `NEEDS_JUDGMENT` (*illustrative*). The documentation states why a comparison is wanted; whether it is really needed is the nurse's call.
  - *Illustrative near-miss:* the chart says only "Lumbar MRI 2024: mild degenerative changes.". That quote refutes C12 (`NOT_MET`), and C13 is `NEEDS_JUDGMENT` with nothing to mark. The nurse sees that no reason for a repeat is given.
- **Authority:** LCD L34220, "a second lumbar MRI, for the same patient, may be allowed providing the documentation indicates that comparative test results were needed to make a more definitive treatment decision". ACR: none needed; the LCD clause is explicit.

## 7. Agreement and adjudication

- **Shared cases.** All three label the same 30 gold validation cases independently (experiment cards, "Partitions"). B7.2 computes pairwise Cohen's κ per criterion. Below 0.70, that criterion's rubric is rewritten and the cases are relabeled.
- **Handing labels in** (`docs/specs/labels-batches.md`):
  - seal your own sheets with `batches seal --annotator <you>`, and post only the hash it prints;
  - share your sealed file only after all three hashes are posted;
  - never send a filled sheet or a label to anyone before then, and never discuss a shared case;
  - the Track B owner collects the three files, and the collect refuses any file whose hash differs from the one posted.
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
- 2026-11-01: Rubric v1, frozen with tree v1 (D-035), copied into Section 6. It replaces Track A's Oct 30 proposed answers and wins over Section 5 where they differ. Track A confirmed one C6 example: the rendered record's exam line "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit." is `MET`.
- 2026-11-02: D-040 (Track A, after gold round 1's settle call) copied into Section 6 from `rubric.v1.md`: C10 counts a clinical question naming a suspected diagnosis; C15 counts a refusal or a stated preference to avoid surgery and injections as `NOT_MET`; C2 needs the care and the persisting symptoms in one quote or run, and counts a dated onset under four weeks before the request as `NOT_MET`. The tree and its hash are unchanged. Sections 5.2, 5.3 and 5.6 brought in line with Section 6: partial denials and normal exams are screens (Q4, Q18), Q13's recorded interest is `NOT_DOCUMENTED`, and the "open" pointers to Q5 to Q9, Q14 and Q15 now give their answers. Round 2a relabels C2, C10 and C15 under it (`docs/specs/labels-batches.md`).
- 2026-11-03: D-044 (Track A) copied into Section 6 from `rubric.v1.md`: C10 counts a clinical question asking the cause of a red-flag finding it names, an item of C5's or C6's claim, fever and chills among them; the presenting complaint alone, plain leg numbness included, stays `NOT_DOCUMENTED`. Section 5.6 brought in line, with a fever-and-chills example. The tree and its hash are unchanged.
