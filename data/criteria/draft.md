# LCD L34220 v40: criteria draft (A5.2)

- **Status:** the list for tree v1. Drafted with Claude Code from the policy text, and checked by the policy steward. Every v1 node was signed off by the steward (`signoffs.v1.json`), and Tracks B and C agreed the rubric (`rubric.v1.md`). Tree v1 was frozen on Nov 1 (D-035); any change now is v2.
- **Source:** the pinned LCD L34220 version 40 (`data/policies/manifest.json`), sections *Coverage Indications, Limitations, and/or Medical Necessity* and *Associated Information* (`docs/specs/ingest.md`).
- **Role in the experiments:** experiment card F1 scores every drafter against this list: rules, logistic regression and Nemotron. Card F1 describes the reference as the steward's; it was drafted with Claude and checked by the steward. Claude is not one of the drafters F1 compares.
- **Feeds:** criteria trees v0 (A6.2) and v1 (A7.1), their red-flag files, the B0 rules, the labeling guide (B5.3) and the generator's manifests.

## Changed for tree v1 (A7.1, Oct 31)

- **The rubric for every leaf** is in `rubric.v1.md`. Tracks B and C agreed to it, with changes.
- **C8's and C9's claims now say what their rubric says.** Stage 2 checks each quote against the claim alone (D-009). In Track C's first run it rejected every C8 and C9 span checked against the old wording. As with C2, the claim carries the rubric's reading, and drifts slightly from its clause.
  - C8 drops "attending or treating". The ordering physician is taken as the treating one, and no leaf checks who signs: in this cohort the order comes from the treating visit, and that is a reported limit.
  - C9 drops "relevant prior treatment", which C2 checks where the policy needs it, and "that support the need", because C9 checks that a finding is present, not whether it justifies the MRI.
  - C9 names exactly what counts: an examination finding or a neurologic deficit (Nov 1, Track C's review). The earlier "such as …" wording let history count.
- **C5's claim adds "a suspected tumor",** from the policy's first red-flag sentence (open question (b)). Stage 2 can then confirm "Concern for metastatic disease" instead of reading it as silence, which would be a red-flag false hold. The claim is now wider than its list clause.
- **The coverage row for acceptance criterion 4** now names a case whose symptoms are under four weeks. Under the rubric, the "started PT last week" near-miss reads `NOT_DOCUMENTED`, and the criterion holds either way.

## Changed since the steward's check (Phase 0 independent review, Oct 30)

- **Added `C14.no_red_flag` (AND) and `C15.aggressive_treatment`.** The degenerative-disc limitation was wrongly listed as covered by C10. It wasn't: C10 accepts any contemplated change, so "MRI for disc disease, considering PT" would have auto-approved against the policy. The tree now has 10 leaves, the maximum.
- **C2's rubric** now says the chart must document that symptoms persisted, so silence about the response is `NOT_DOCUMENTED`, never `MET`. The second pass, below, changes C2's claim too.
- **C12's claim is now "no previous lumbar MRI" (for the same patient).** "For this condition" narrowed it. The stricter reading sends more cases to C13, which escalates them.
- **The decisions below now say which ones need the group, and possibly the contract.** The taxonomy no longer claims that red flags can never be `JUDGMENT`: that came from Track C's v0 code, not from the policy.
- **The coverage table states each row's assumptions.** It has a new row for a near-miss in a chart that is silent on red flags.
- **Open questions** now cover "suspected tumor" and the other red-flag conditions that are missing from the list.
- **Second review pass:**
  - C15's clause is the whole sentence, and its claim keeps the sentence's scope (decision 6). Previously it applied the limitation to every case without a red flag.
  - C2's claim now states the rubric's reading of "reasonable trial", because stage 2 never sees the rubric.
  - Decision 3 is marked as Track C's call in C10.1.
- **Third review pass:**
  - C15 is now listed in decision 1, as a group decision with contract weight.
  - The Track B flag covers all of C15's claim.
  - Decision 1 records the trade-off around C2's claim and card F1.

## Decisions to check first

1. **`C2.conservative_mgmt` is typed `TEMPORAL` (a group decision, with contract weight).**
   - **Why `TEMPORAL`:**
     - acceptance criterion 5 needs a case whose conservative-care record is removed to come back `INSUFFICIENT_DOCUMENTATION`, with this criterion in the missing list;
     - spec F3 says "a missed record, such as therapy at an outside clinic noted only in shorthand, yields a documentation request naming the exact criterion".
     
     A `JUDGMENT` leaf is never `NOT_DOCUMENTED`, so neither could happen.
   - **The claim carries the rubric's reading.** Stage 2 sees only the claim (D-009), so C2's claim states the working definition. Otherwise the verifier, not the rubric, would decide what "reasonable" means. The trade-off: card F1's judges, for whom the LCD wording decides, may score this claim as broader than its clause, unless the card treats the rubric as part of the reference.
   - **C15 carries the same weight.** Its rubric must define "uncomplicated" disc disease without clinical judgment. If that can't be done, C15 becomes `JUDGMENT`. Every case without a red flag then reads `NEEDS_JUDGMENT` on that path, and acceptance criterion 5 fails there too.
   - **The price.** The spec's scoping condition 3 types a criterion `JUDGMENT` when its rubric needs clinical judgment. So the A7.1 rubric must settle "reasonable" without one: any conservative care (physical therapy, medication, home exercise, activity changes and so on) lasting at least four weeks, **with the chart documenting that symptoms persisted**.
   - **If the team can't write that rubric,** C2 becomes `JUDGMENT`, and acceptance criterion 5 and F3 need a signed amendment.
2. **`C10.treatment_change` is typed `OBJECTIVE` (a group decision).**
   - **What it checks.** Only that the referring record states which diagnosis, or which treatment decision, the MRI is for. It does not check whether the MRI would really change treatment.
   - **The alternative.** PLAN.md §9.1 expected "will affect treatment" to be `JUDGMENT`. This leaf is on every path, so that would make auto-approval impossible for every case. That would be a finding to report (PLAN.md §16), and coverage would stop being the headline metric.
3. **Repeat imaging (`C11`–`C13`)** gives the tree its `JUDGMENT` leaf, which acceptance criterion 6 needs.
   - **The cost.** A chart silent on prior imaging gets a records request, even for a red-flag patient. That counts towards the reported red-flag false holds.
   - **Decided (policy steward, Oct 30):** a clear red flag with only missing records (C8, C9, C10 or C12) gets a records request, not a nurse review, because the nurse would have nothing to decide on. Only a doubtful red flag goes to the nurse (D-021).
   - **Who decides.** This is the policy steward's request. Outcome precedence is Track C's to finalize, in C10.1's ADR (PLAN.md §5). Track C's v0 code already behaves this way.
4. **The 17 red flags are grouped into three leaves,** to stay within 10. The list happens to be in that order, so each group is one unbroken passage.
   - **All three are `OBJECTIVE`,** because each is a history item or exam finding written in the chart. The rubric must define "clinically significant", "progressive" and "other nerve root compromise". For example: is radiating leg pain on its own nerve-root compromise? This is F1's broad-category slice.
   - **For Track C:** aggregate v0 escalates whenever a red-flag leaf is `NEEDS_JUDGMENT`, including a leaf typed `JUDGMENT`, which always is. PLAN.md §5 defines a doubtful red flag more narrowly, as conflicting evidence or disagreeing samples. If a red-flag leaf ever needs the `JUDGMENT` type, that code must change first, or every case that doesn't auto-approve escalates.
5. **The no-red-flag path (C14) comes before the red flags under `C1`.** A chart silent on both then asks for conservative-care records, not for "a red flag" (the records request breaks ties by child order).
6. **`C15` keeps the degenerative-disc limitation's own scope.**
   - Its clause is the whole sentence, and its claim is met either way the policy allows: the MRI isn't for uncomplicated disc disease or a herniated disc, or surgery or another aggressive treatment, such as an injection, is under consideration.
   - **Rubric (decided Oct 31, `rubric.v1.md`).** Without a red flag, an MRI for low back pain or sciatica is presumed to evaluate disc disease. Only a red-flag condition is another purpose; stenosis, spondylosis and other degenerative labels count as disc disease. So C15 turns on whether surgery or an injection is under consideration: `NOT_MET` when the chart rules them out, `NOT_DOCUMENTED` when it is silent.
   - The claim is a disjunction, which may be harder for the stage-2 NLI model. That is the price of matching the clause's scope.

## Tree

```
C0.root                          AND
├── C1.indication                OR
│   ├── C14.no_red_flag          AND
│   │   ├── C2.conservative_mgmt         LEAF  TEMPORAL
│   │   └── C15.aggressive_treatment     LEAF  OBJECTIVE
│   └── C3.red_flag              OR
│       ├── C4.rf_trauma                 LEAF  OBJECTIVE  red flag
│       ├── C5.rf_cancer_infection       LEAF  OBJECTIVE  red flag
│       └── C6.rf_neurologic             LEAF  OBJECTIVE  red flag
├── C7.documentation             AND
│   ├── C8.signed_order              LEAF  OBJECTIVE
│   ├── C9.findings_documented       LEAF  OBJECTIVE
│   └── C10.treatment_change         LEAF  OBJECTIVE
└── C11.imaging_history          OR
    ├── C12.first_lumbar_mri         LEAF  OBJECTIVE
    └── C13.repeat_mri_needed        LEAF  JUDGMENT
```

10 leaves: 8 `OBJECTIVE`, 1 `TEMPORAL`, 1 `JUDGMENT`. The IDs C14 and C15 are new; existing IDs are unchanged, since they have already been shared.

## Nodes

Clauses are copied from the policy text. The text mixes curly and straight quotes, so compare them character by character. A clause marked *from … through …* is a run of consecutive list items. In the parsed policy, those are consecutive lines with no bullets (`docs/specs/ingest.md`). A6.2 turns each clause into exact offsets and checks it with stage 1 (`check_tree`).

### C0.root

- **Operator:** AND
- **Verbatim clause:** "History and clinical findings are critical factors to determine when a lumbar MRI is needed in order to efficiently manage low back pain and related disorders."
- **Children:** C1.indication, C7.documentation, C11.imaging_history

### C1.indication

- **Operator:** OR
- **Verbatim clause:** "spinal imaging tests are not generally necessary during the first month of symptoms except when a "red flag" (suggesting a medically emergent condition) is noted on the medical history and physical examination"
- **Children:** C14.no_red_flag, C3.red_flag

### C14.no_red_flag

- **Operator:** AND
- **Verbatim clause:** "For example, for a patient with low back pain syndrome where there is no known injury, history of cancer, or septic disorder and there are no symptoms or signs suggesting nerve root disorder or spinal cord dysfunction (i.e. no "red flags"), MRI will be covered only if the patient has not responded to a reasonable trial of conservative management lasting at least four weeks."
- **Children:** C2.conservative_mgmt, C15.aggressive_treatment

### C2.conservative_mgmt

- **Operator:** LEAF
- **Parent:** C14.no_red_flag
- **Verbatim clause:** "the patient has not responded to a reasonable trial of conservative management lasting at least four weeks"
- **Type:** TEMPORAL
- **Why this type:** A duration check (at least four weeks), plus documented persistence of symptoms. "Reasonable" is settled once in the rubric (decision 1).
- **Claim:** "The patient's symptoms persisted through at least four weeks of conservative management, such as physical therapy, medication or home exercise." Stage 2 sees only the claim, never the rubric (D-009), so the claim states the rubric's reading of "reasonable trial" itself.
- **Red flag:** no

### C15.aggressive_treatment

- **Operator:** LEAF
- **Parent:** C14.no_red_flag
- **Verbatim clause:** "A lumbar MRI used to evaluate uncomplicated degenerative disc disease or herniated nucleus pulposus is not considered medically necessary when a surgical intervention or other aggressive treatment (e.g. intervertebral joint injection) is not under consideration."
- **Type:** OBJECTIVE
- **Why this type:** The chart states what the MRI is evaluating, and whether a surgical referral or an injection is planned (decision 6).
- **Claim:** "Either the MRI is not being used to evaluate uncomplicated degenerative disc disease or a herniated disc, or a surgical intervention or other aggressive treatment, such as an intervertebral joint injection, is under consideration."
- **Red flag:** no

### C3.red_flag

- **Operator:** OR
- **Verbatim clause:** ""Red flags" include:"
- **Children:** C4.rf_trauma, C5.rf_cancer_infection, C6.rf_neurologic

### C4.rf_trauma

- **Operator:** LEAF
- **Parent:** C3.red_flag
- **Verbatim clause:** from "Major trauma" through "Minor trauma in a potentially osteoporotic patient" (2 list items)
- **Type:** OBJECTIVE
- **Why this type:** A documented history item.
- **Claim:** "The patient has had major trauma, or minor trauma while potentially osteoporotic."
- **Red flag:** yes

### C5.rf_cancer_infection

- **Operator:** LEAF
- **Parent:** C3.red_flag
- **Verbatim clause:** from "History of cancer" through "Pain that worsens when supine or at night" (8 list items: history of cancer, fever, chills, unexplained weight loss, recent bacterial infection, IV drug abuse, immune suppression, pain that worsens when supine or at night)
- **Type:** OBJECTIVE
- **Why this type:** Documented history or symptoms.
- **Claim:** "The patient has at least one of these: a history of cancer, a suspected tumor, fever, chills, unexplained weight loss, a recent bacterial infection, IV drug abuse, immune suppression, or pain that worsens when supine or at night."
- **Red flag:** yes

### C6.rf_neurologic

- **Operator:** LEAF
- **Parent:** C3.red_flag
- **Verbatim clause:** from "Saddle anesthesia" through "Other nerve root compromise" (7 list items: saddle anesthesia, recent onset of bladder dysfunction, clinically significant or progressive neurologic deficit in the lower extremity, unexpected laxity of the anal sphincter, perianal or perineal sensory loss, clinically significant motor weakness, other nerve root compromise)
- **Type:** OBJECTIVE
- **Why this type:** Documented examination findings. The vague qualifiers are settled in the rubric (decision 4).
- **Claim:** "The patient has at least one of these: saddle anesthesia, recent onset of bladder dysfunction, a clinically significant or progressive neurologic deficit in the lower extremity, unexpected laxity of the anal sphincter, perianal or perineal sensory loss, clinically significant motor weakness, or other nerve root compromise."
- **Red flag:** yes

### C7.documentation

- **Operator:** AND
- **Verbatim clause:** "Documentation Requirements"
- **Children:** C8.signed_order, C9.findings_documented, C10.treatment_change

### C8.signed_order

- **Operator:** LEAF
- **Parent:** C7.documentation
- **Verbatim clause:** "An attending/treating physician’s order is required for each test. The order must be properly signed and dated."
- **Type:** OBJECTIVE
- **Why this type:** An order in the record, with a signature and a date.
- **Claim:** "The MRI order is signed and dated by the physician who ordered it."
- **Red flag:** no

### C9.findings_documented

- **Operator:** LEAF
- **Parent:** C7.documentation
- **Verbatim clause:** "The clinical findings and relevant prior treatment that support the need for the MRI must be documented in the MRI report or clinical record"
- **Type:** OBJECTIVE
- **Why this type:** Findings written in the record.
- **Claim:** "A clinician has documented an examination finding or a neurologic deficit for the patient's back condition."
- **Red flag:** no

### C10.treatment_change

- **Operator:** LEAF
- **Parent:** C7.documentation
- **Verbatim clause:** "The medical record of the referring physician must support a contemplated diagnosis or treatment change derived from the MRI findings."
- **Type:** OBJECTIVE
- **Why this type:** The referring note states what the MRI is for (decision 2).
- **Claim:** "The referring physician's record documents a diagnosis or treatment change under consideration that depends on the MRI findings."
- **Red flag:** no

### C11.imaging_history

- **Operator:** OR
- **Verbatim clause:** "Normally only one lumbar MRI is sufficient to diagnose the patient's condition. However, a second lumbar MRI, for the same patient, may be allowed providing the documentation indicates that comparative test results were needed to make a more definitive treatment decision."
- **Children:** C12.first_lumbar_mri, C13.repeat_mri_needed

### C12.first_lumbar_mri

- **Operator:** LEAF
- **Parent:** C11.imaging_history
- **Verbatim clause:** "Normally only one lumbar MRI is sufficient to diagnose the patient's condition."
- **Type:** OBJECTIVE
- **Why this type:** Prior imaging is stated in the record, or it isn't.
- **Claim:** "The patient has not had a previous lumbar MRI."
- **Red flag:** no

### C13.repeat_mri_needed

- **Operator:** LEAF
- **Parent:** C11.imaging_history
- **Verbatim clause:** "a second lumbar MRI, for the same patient, may be allowed providing the documentation indicates that comparative test results were needed to make a more definitive treatment decision"
- **Type:** JUDGMENT
- **Why this type:** Whether a comparison is "needed" for a "more definitive" decision is a clinical call.
- **Claim:** "The documentation shows that comparing a new lumbar MRI with the previous one is needed to make a more definitive treatment decision."
- **Red flag:** no

## Red-flag leaves

`C4.rf_trauma`, `C5.rf_cancer_infection`, `C6.rf_neurologic`

## Coverage check (PLAN.md §9.1)

**Passes, given decisions 1 and 2.** Two approval paths are made only of `OBJECTIVE` and `TEMPORAL` leaves:
- **red flag:** C4, C5 or C6, plus C8, C9, C10 and C12;
- **no red flag:** C2 and C15, plus C8, C9, C10 and C12.

The only `JUDGMENT` leaf, C13, is reached only when a prior lumbar MRI is documented. If decision 1 or 2 goes to `JUDGMENT`, the check changes, as described there.

**Checked on Oct 30, and re-checked by code on Oct 31** (`verify_cli coverage`, which runs every row below), against Track C's tree walk (`decide.status_outcome`, version 0), with red flags C4–C6.
- **These are leaf statuses, not real cases.** Each row assumes every leaf is `MET`, except two:
  - C13 is `NEEDS_JUDGMENT` (as always);
  - the three red flags are `NOT_MET` (refuted, "no red flags").
- **Each row lists only what differs** from that.

| Scenario | Leaves that differ | Outcome |
|---|---|---|
| Nothing changed: conservative care met | none | `AUTO_APPROVE` |
| C6 met; C2 and C15 not documented | C6 `MET`; C2, C15 `NOT_DOCUMENTED` | `AUTO_APPROVE` |
| Acceptance criterion 5: C2 not documented (conservative-care record removed) | C2 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C2 |
| Red flags and C2 not documented (a silent chart) | C4, C5, C6, C2 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C2 |
| Acceptance criterion 4: a planted negation, symptoms under four weeks | C2 `NOT_MET` | `ESCALATE` |
| C2 refuted, red flags not documented | C2 `NOT_MET`; C4, C5, C6 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C4. The only open path is a red flag, and the tie-break picks C4; see the flags for Track C. |
| C15 refuted (an MRI for uncomplicated disc disease, with no surgery or injection considered) | C15 `NOT_MET` | `ESCALATE` |
| C15 not documented | C15 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C15 |
| Acceptance criterion 6: C12 refuted (prior lumbar MRI documented) | C12 `NOT_MET` | `ESCALATE` (through C13) |
| A doubtful red flag (D-021), C2 not documented | C6 `NEEDS_JUDGMENT`; C2 `NOT_DOCUMENTED` | `ESCALATE`, never a records request |
| C6 met; C2 and C12 not documented | C6 `MET`; C2, C12 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C12 (decision 3) |
| C8 not documented (order not shown as signed) | C8 `NOT_DOCUMENTED` | `INSUFFICIENT_DOCUMENTATION`, missing C8 |

## Clauses left out, and why

| Clause (start) | Why it is not its own criterion |
|---|---|
| "Lumbar MRI may be indicated for a patient with a “red-flag” condition , such as …" | Its conditions are partly in the red-flag list, and partly not: "suspected tumor", "herniated intervertebral disc with nerve compression" and "a major neurological problem". See the open questions. |
| ""Red flags" are identified through an appropriate history plus a physical examination …" | How red flags are found. It belongs in the rubric. |
| "For a "non-red flag" condition, the MRI may be appropriate after 1 month of symptoms." / "If a patient's limitations … do not improve within four weeks …" | Covered by C2's four-week trial. |
| "When the findings will not affect the treatment choices, the test is not reasonable or necessary." | Covered by C10, to the extent a chart can show it. Whether the findings really would change treatment is not checked. |
| "A lumbar MRI that is a duplication of other imaging studies (such as a spinal CT scan) …" | Close to repeat imaging. See the open questions. |
| Contraindications: contrast allergy, pregnancy, technical component alone | About how or whether the scan can be done safely, not about whether it is medically necessary. The policy leaves pregnancy "to be handled at the discretion of the primary doctor". |
| MRI description, contrast uses, FDA-approved units, investigational uses, sequences, professional-component payment, multi-position MRI, IDTF enrollment, ICD-10 support, legibility, multiple scans | Facility, technique, billing or coding rules, not something the patient's chart shows. |

## Open questions (settled Oct 31)

The policy steward settled both for v1. The labeling rubric for every leaf is in `rubric.v1.md`.
- **Red-flag conditions missing from the list.** **Decided: (b),** through the C5 and C6 rubrics. "Suspected tumor", "herniated intervertebral disc with nerve compression" and "a major neurological problem" are named in the first red-flag sentence, but not in the list. Without them, a patient with, say, a suspected tumor but no listed red flag goes down the no-red-flag path: a false hold, the costliest error. The options:
  - (a) A fourth red-flag leaf. Its clause would be that sentence, and the tree would have 11 leaves, so one must go. C9 is the most redundant, because a met indication leaf already is documented findings.
  - (b) The C5 and C6 rubrics count a documented suspicion of tumor, or of nerve compression.

  "A major neurological problem" would probably be `UNRESOLVABLE` as its own leaf; it is reported here rather than hidden.
- **CT duplication:** should it join the imaging-history branch? **Decided: no.** The cohort has no prior lumbar CT, so a check would never fire. It stays in "Clauses left out".

## Flags for the other tracks

- **Track B (Deva):** the leaves C8 (a signed and dated order), C10 (what the referring physician wants the MRI to decide), C12 (prior lumbar imaging) and C15 (what the MRI is evaluating, and whether surgery or an injection is under consideration) need something in the chart to read. Real PA requests carry an order and a referral reason, so it's realistic for the generator to include these. Their absence would then be a deliberate `NOT_DOCUMENTED` injection at a rate you set (B5.2). The generator never sees the claim text (card F1).
  - **Acceptance criterion 5's cases** (conservative-care record removed) must leave C15 met or silent. If C15 is refuted, the case escalates instead of coming back `INSUFFICIENT_DOCUMENTATION`.
- **Track C (Ishan):**
  - **Rule 3:** see decision 4.
  - **Tie-breaks:** the records request depends on child order (decision 5). Among red flags it picks C4 (the coverage table), which is arbitrary.
  - **Decision 3** is the steward's request for C10.1's ADR.
  - **Card F1** assumes the red-flag list is one leaf, and "other nerve-root compromise" its own; here they are three leaves and one item of C6. Its test groups (red flags and conservative care) hold 4 of the 10 leaves: C2 and C4–C6. C15 comes from the degenerative-disease group, which is in validation. C2's `TEMPORAL` type also means no drafter can make the dangerous typing error on it. Please adjust the card's scoring if needed.
  - **PLAN.md §7.4** doesn't list `red_flags.vN.json` yet.
