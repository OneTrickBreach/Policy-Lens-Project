# LCD L34220 v40: criteria draft (A5.2)

- **Status:** draft. Drafted with Claude Code from the policy text; **the policy steward checks every node** before it goes to Track B and Track C.
- **Source:** the pinned LCD L34220 version 40 (`data/policies/manifest.json`), sections *Coverage Indications, Limitations, and/or Medical Necessity* and *Associated Information* (`docs/specs/ingest.md`).
- **Role in the experiments:** this list is the reference that experiment card F1 scores every drafter against: rules, logistic regression and Nemotron. Claude is not one of them.
- **Feeds:** criteria tree v0 (A6.2), `red_flags.v0.json`, the B0 rules, the labeling guide (B5.3) and the generator's manifests.

## Decisions to check first

1. **`C2.conservative_mgmt` is typed `TEMPORAL`, not `JUDGMENT`.** The taxonomy's own example calls "reasonable" trial a judgment. But acceptance criterion 5 (spec §7) requires a case whose conservative-care record is removed to come back `INSUFFICIENT_DOCUMENTATION`, with this criterion in the missing list. A `JUDGMENT` leaf is never `NOT_DOCUMENTED`, so that case would escalate instead (see the coverage check). "Reasonable" is therefore settled once, in the rubric (D-020): **any** conservative care for at least four weeks, with no response documented. Typing it `JUDGMENT` would need a contract amendment.
2. **`C10.treatment_change` is typed `OBJECTIVE`.** PLAN.md §9.1 expects "will affect treatment" to be a judgment. This leaf applies to every path, though, so a `JUDGMENT` type would make auto-approval impossible for every case. As `OBJECTIVE`, it needs the referring note to say which diagnosis or treatment decision the MRI will inform.
3. **Repeat imaging (`C11`–`C13`)** gives the tree its `JUDGMENT` leaf, which acceptance criterion 6 needs. The cost is that a chart silent on prior imaging gets a records request, even for a red-flag patient. **Decided (policy steward, Oct 30):** that is intended. When a red flag is clear and only records are missing (C8, C9, C10 or C12), the case gets a records request, not a nurse review, because the nurse would have nothing to decide on. Only a doubtful red flag goes to the nurse (D-021). The alternative: drop `C12`, and make `C13` a third indication path. That stops escalating repeat MRIs, though, so the tree no longer applies "normally only one lumbar MRI".
4. **The 17 red flags are grouped into three leaves,** to stay within 8–10 leaves. The list happens to be in that order, so each group is one unbroken passage. All three are `OBJECTIVE`. Rule 3 (D-021) escalates any case where a red-flag leaf needs judgment, and a `JUDGMENT` leaf always does, so a `JUDGMENT` red flag would escalate every case that doesn't auto-approve. The rubric must define "clinically significant", "progressive" and "other nerve root compromise". For example: is radiating leg pain on its own nerve-root compromise? This is F1's broad-category slice.
5. **Conservative care comes before the red flags under `C1`.** A chart silent on both then asks for conservative-care records, not for "a red flag" (the records request breaks ties by child order).

## Tree

```
C0.root                      AND
├── C1.indication            OR
│   ├── C2.conservative_mgmt     LEAF  TEMPORAL
│   └── C3.red_flag          OR
│       ├── C4.rf_trauma             LEAF  OBJECTIVE  red flag
│       ├── C5.rf_cancer_infection   LEAF  OBJECTIVE  red flag
│       └── C6.rf_neurologic         LEAF  OBJECTIVE  red flag
├── C7.documentation         AND
│   ├── C8.signed_order          LEAF  OBJECTIVE
│   ├── C9.findings_documented   LEAF  OBJECTIVE
│   └── C10.treatment_change     LEAF  OBJECTIVE
└── C11.imaging_history      OR
    ├── C12.first_lumbar_mri     LEAF  OBJECTIVE
    └── C13.repeat_mri_needed    LEAF  JUDGMENT
```

9 leaves: 7 `OBJECTIVE`, 1 `TEMPORAL`, 1 `JUDGMENT`.

## Nodes

Clauses are copied from the policy text. The text mixes curly and straight quotes, so compare them character by character. A clause marked *from … through …* is a run of consecutive list items. A6.2 turns each clause into exact offsets in the parsed policy and checks it with stage 1 (`check_tree`).

### C0.root

- **Operator:** AND
- **Verbatim clause:** "History and clinical findings are critical factors to determine when a lumbar MRI is needed in order to efficiently manage low back pain and related disorders."
- **Children:** C1.indication, C7.documentation, C11.imaging_history

### C1.indication

- **Operator:** OR
- **Verbatim clause:** "spinal imaging tests are not generally necessary during the first month of symptoms except when a "red flag" (suggesting a medically emergent condition) is noted on the medical history and physical examination"
- **Children:** C2.conservative_mgmt, C3.red_flag

### C2.conservative_mgmt

- **Operator:** LEAF
- **Parent:** C1.indication
- **Verbatim clause:** "the patient has not responded to a reasonable trial of conservative management lasting at least four weeks"
- **Type:** TEMPORAL
- **Why this type:** The check is a duration (at least four weeks), plus documented non-response. "Reasonable" is defined once in the rubric (decision 1).
- **Claim:** "The patient has not responded to a trial of conservative management lasting at least four weeks."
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
- **Claim:** "The patient has at least one of these: a history of cancer, fever, chills, unexplained weight loss, a recent bacterial infection, IV drug abuse, immune suppression, or pain that worsens when supine or at night."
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
- **Claim:** "The MRI was ordered by the patient's attending or treating physician, and the order is signed and dated."
- **Red flag:** no

### C9.findings_documented

- **Operator:** LEAF
- **Parent:** C7.documentation
- **Verbatim clause:** "The clinical findings and relevant prior treatment that support the need for the MRI must be documented in the MRI report or clinical record"
- **Type:** OBJECTIVE
- **Why this type:** Findings written in the record.
- **Claim:** "The clinical record documents the clinical findings, and any relevant prior treatment, that support the need for the MRI."
- **Red flag:** no

### C10.treatment_change

- **Operator:** LEAF
- **Parent:** C7.documentation
- **Verbatim clause:** "The medical record of the referring physician must support a contemplated diagnosis or treatment change derived from the MRI findings."
- **Type:** OBJECTIVE
- **Why this type:** The referring note states what the MRI will decide (decision 2).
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
- **Claim:** "The patient has not had a previous lumbar MRI for this condition."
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

**Passes.** Two approval paths are made only of `OBJECTIVE` and `TEMPORAL` leaves:
- **red flag:** C4, C5 or C6, plus C8, C9, C10 and C12;
- **conservative care:** C2, plus C8, C9, C10 and C12.

The only `JUDGMENT` leaf, C13, is reached only when a prior lumbar MRI is documented.

**Checked on Oct 30** against Track C's tree walk (`decide.status_outcome`, version 0), with red flags C4–C6. The rows below are leaf statuses, not real cases; leaves not listed are `MET`, and C13 is always `NEEDS_JUDGMENT`.

| Scenario | Outcome |
|---|---|
| Conservative care met, red flags refuted | `AUTO_APPROVE` |
| Red flag met, no conservative care documented | `AUTO_APPROVE` |
| Acceptance criterion 5: conservative-care record removed | `INSUFFICIENT_DOCUMENTATION`, missing C2 |
| Chart silent on red flags and on conservative care | `INSUFFICIENT_DOCUMENTATION`, missing C2 |
| Acceptance criterion 4: near-miss ("started PT last week"), C2 `NOT_MET` | `ESCALATE` |
| Acceptance criterion 6: prior lumbar MRI documented, C12 `NOT_MET` | `ESCALATE` (through C13) |
| Doubtful red flag (D-021): C6 `NEEDS_JUDGMENT` | `ESCALATE`, never a records request |
| Red flag met, imaging history silent | `INSUFFICIENT_DOCUMENTATION`, missing C12 (decision 3) |
| Order not documented as signed | `INSUFFICIENT_DOCUMENTATION`, missing C8 |

## Clauses left out, and why

| Clause (start) | Why it is not a criterion |
|---|---|
| "Lumbar MRI may be indicated for a patient with a “red-flag” condition , such as …" | Covered by the red-flag list, which is more specific. Its "major neurological problem" and "herniated intervertebral disc with nerve compression" are broader: see the open questions. |
| ""Red flags" are identified through an appropriate history plus a physical examination …" | How red flags are found. It belongs in the rubric. |
| "For a "non-red flag" condition, the MRI may be appropriate after 1 month of symptoms." / "If a patient's limitations … do not improve within four weeks …" | Covered by C2's four-week trial. |
| "A lumbar MRI used to evaluate uncomplicated degenerative disc disease or herniated nucleus pulposus is not considered medically necessary when …" / "When the findings will not affect the treatment choices …" | Covered by C10. See the open questions. |
| "A lumbar MRI that is a duplication of other imaging studies (such as a spinal CT scan) …" | Close to repeat imaging. See the open questions. |
| Contraindications (contrast allergy, pregnancy, technical component alone) | Left to the ordering doctor ("at the discretion of the primary doctor"); not a coverage condition about the patient's need. |
| MRI description, contrast uses, FDA-approved units, investigational uses, sequences, professional-component payment, multi-position MRI, IDTF enrollment, ICD-10 support, legibility, multiple scans | Facility, technique, billing or coding rules, not something the patient's chart shows. |

## Open questions

- **"Herniated intervertebral disc with nerve compression" and "a major neurological problem"** appear as red-flag examples in the first red-flag sentence, but not in the list. Should C6's rubric count them, or are they covered by "other nerve root compromise"?
- **The degenerative-disc limitation:** should it be its own leaf, rather than folded into C10? It applies only to uncomplicated disc disease, and a separate leaf would take the tree to 10.
- **CT duplication:** should it join the imaging-history branch?

## Flags for the other tracks

- **Track B (Deva):**
  - every case needs an MRI order document showing it is signed and dated (C8);
  - every case needs a referral note stating what the MRI will decide (C10);
  - every case needs a statement of prior lumbar imaging (C12).

  Otherwise those leaves read `NOT_DOCUMENTED` in every case. The generator never sees the claim text (card F1).
- **Track C (Ishan):**
  - Under rule 3, a red-flag leaf typed `JUDGMENT` would escalate every case, which is why all three are `OBJECTIVE`.
  - The records request depends on child order for ties (decision 5).
  - **Please keep the current behaviour in C10.1.** A clear red flag with only missing records gets `INSUFFICIENT_DOCUMENTATION`, not `ESCALATE` (decision 3).
