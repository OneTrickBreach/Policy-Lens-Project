# nemotron-3.5-super drafts compared with tree v0

Prompt `criteria-draft-v3`, role `extraction_free_candidate`. A draft leaf matches a reference leaf when their clauses share at least 50% of their combined characters (card F1). Input for the A7.1 sign-off, not card F1's scored experiment.

## Sample 0

**Failed:** unreadable answer: Expecting ',' delimiter: line 1 column 2199 (char 2198)

## Sample 1

**Failed:** unreadable answer: Expecting ',' delimiter: line 1 column 10858 (char 10857)

## Sample 2

Model `nvidia/nemotron-3.5-super-vl:free`, 6 placed leaves, a schema-valid tree, but outside the 8–10 leaves PLAN.md §3 asks for.

| Reference leaf | Type | Draft leaf | Draft type | Claims |
|---|---|---|---|---|
| `C2.conservative_mgmt` | temporal | `C5.conservative_four_weeks` | temporal | v0: The patient's symptoms persisted through at least four weeks of conservative management, such as physical therapy, medication or home exercise.<br>draft: The patient has not responded to a reasonable trial of conservative management lasting at least four weeks. |
| `C15.aggressive_treatment` | objective | `C8.surgery_or_aggressive_under_consideration` | judgment (differs) | v0: Either the MRI is not being used to evaluate uncomplicated degenerative disc disease or a herniated disc, or a surgical intervention or other aggressive treatment, such as an intervertebral joint injection, is under consideration.<br>draft: If the lumbar MRI is to evaluate uncomplicated degenerative disc disease or herniated nucleus pulposus, a surgical intervention or other aggressive treatment is under consideration. |
| `C4.rf_trauma` | objective | none | | The patient has had major trauma, or minor trauma while potentially osteoporotic. |
| `C5.rf_cancer_infection` | objective | none | | The patient has at least one of these: a history of cancer, fever, chills, unexplained weight loss, a recent bacterial infection, IV drug abuse, immune suppression, or pain that worsens when supine or at night. |
| `C6.rf_neurologic` | objective | none | | The patient has at least one of these: saddle anesthesia, recent onset of bladder dysfunction, a clinically significant or progressive neurologic deficit in the lower extremity, unexpected laxity of the anal sphincter, perianal or perineal sensory loss, clinically significant motor weakness, or other nerve root compromise. |
| `C8.signed_order` | objective | none | | The MRI was ordered by the patient's attending or treating physician, and the order is signed and dated. |
| `C9.findings_documented` | objective | none | | The clinical record documents the clinical findings, and any relevant prior treatment, that support the need for the MRI. |
| `C10.treatment_change` | objective | none | | The referring physician's record documents a diagnosis or treatment change under consideration that depends on the MRI findings. |
| `C12.first_lumbar_mri` | objective | none | | The patient has not had a previous lumbar MRI. |
| `C13.repeat_mri_needed` | judgment | none | | The documentation shows that comparing a new lumbar MRI with the previous one is needed to make a more definitive treatment decision. |

Draft leaves matching no reference leaf: 4
- `C2.red_flag` (objective): The patient has a red-flag condition such as a suspected tumor, infection, herniated intervertebral disc with nerve compression, or a major neurological problem.
- `C4.no_red_flags` (objective): The patient has no known injury, no history of cancer, no septic disorder, and no symptoms or signs suggesting nerve root disorder or spinal cord dysfunction (no red flags).
- `C6.symptoms_persist_four_weeks` (temporal): The patient's limitations due to low back symptoms do not improve within four weeks.
- `C7.treatment_impact` (judgment): The information gained from the lumbar MRI will be used for medical decision-making and the findings will affect the patient's treatment choices.
