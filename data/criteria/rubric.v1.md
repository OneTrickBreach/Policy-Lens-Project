# Labeling rubric for tree v1: Track A's draft (A7.1, D-020)

- **What this is.** Track A's draft of the per-criterion rubric, in the template of `docs/labeling-guide.md` §6. It is for the three of us to finish and merge there.
- **How each answer is marked:**
  - **Decided:** the policy steward's call (Oct 31);
  - **Proposed:** follows the guide's current default, for the team to confirm.
- **Authority.** It is the LCD L34220 clause. Where the LCD is silent, the ACR Appropriateness Criteria apply, and a person fills in that citation (topic and variant only). No model reads ACR text (D-014).
- **Examples.** They are quotes from the paper cases, with their labels written as stance/support.

## Rules for every leaf

1. **Each quote on its own** (Decided, guide Q2). A quote is `ENTAILED` only if it settles the leaf by itself; quotes aren't added up. The blocks below say what a single quote settles for each leaf. That matches the pipeline, which verifies quote by quote.
2. **Carried-forward text counts** (Decided, Q11), unless a later entry contradicts it, and then the leaf is `NEEDS_JUDGMENT`. For a repeated sentence, mark its last occurrence (the guide's rule).
3. **A contradiction** is `NEEDS_JUDGMENT` (Proposed, Q1). Both sides are `ENTAILED`, and neither the patient's report nor the source record wins.
4. **Quote a list sentence whole,** once under each leaf it bears on (Proposed, Q3, the guide's default).
5. **Look-alikes** get the stance they look like, with `NOT_ENTAILED` (the guide's rule). That covers another test, another body part or an earlier episode.

## Answers to the guide's questions (§5.9)

| # | Question | Answer | |
|---|---|---|---|
| 1 | Patient report vs source record | Always `NEEDS_JUDGMENT`; neither wins | Proposed |
| 2 | Adding quotes up | No: each quote on its own | Decided |
| 3 | Clause quotes | Quote the whole list sentence, once per leaf | Proposed |
| 4 | Near-complete denials | A documented history-and-exam screen refutes the whole red-flag leaf: `NOT_MET`, `REFUTES`/`ENTAILED`, even if some items go unmentioned | Decided; **reverses Track A's Oct 30 proposal** |
| 5 | Saddle numbness | Denying it also denies perianal or perineal sensory loss | Proposed |
| 6 | "no recent trauma" | Denies C4, minor trauma included; "recent" means this episode | Proposed |
| 7 | "Potentially osteoporotic" | A documented risk counts (osteoporosis, osteopenia, long-term steroid use, a prior fragility fracture). A record that rules it out refutes. Otherwise `NEEDS_JUDGMENT` | Decided |
| 8 | Radicular symptoms | Not C6 without an objective sign | Decided |
| 9 | Symptoms shorter than four weeks | C2 is `NOT_MET`, citing the symptom duration as `REFUTES`/`ENTAILED` | Proposed |
| 10 | "The ordering physician" | Read as the treating physician when the same visit note plans the MRI | Proposed |
| 11 | Carried-forward negatives | Count, unless contradicted | Decided |
| 12 | C9's reach | Presence, not merit (Decided). An unsigned order's indication is clinician documentation for C9; C8 handles the signature (Proposed) | Decided / Proposed |
| 13 | Patient interest | Counts once the physician commits to act on it ("will discuss after imaging"); interest only recorded is `NEEDS_JUDGMENT` | Proposed |
| 14 | Epidural steroid injection | Is "other aggressive treatment" | Proposed |
| 15 | C15's first half without a red flag | Presumed: the MRI evaluates disc disease, and nothing is cited for it, unless the chart names another purpose | Decided |
| 16 | Silence on prior imaging | C12 is `NOT_DOCUMENTED`. Track B's generator states imaging history in most charts, so that leaving it out is a deliberate injection | Decided |

**Also decided (Oct 31):**
- **C8:** a pending or unsigned signature makes C8 `NOT_MET`.
- **Conditions outside the red-flag list.** "Suspected tumor", "herniated intervertebral disc with nerve compression" and "a major neurological problem" are read into C5 and C6, not added as a leaf.
- **CT duplication** stays out of the tree. The cohort has no prior lumbar CT, so a check would never fire.

## Per-criterion blocks

### C2.conservative_mgmt: conservative care   (type: TEMPORAL)
- **Claim:** The patient's symptoms persisted through at least four weeks of conservative management, such as physical therapy, medication or home exercise.
- **MET when:** a quote shows at least four weeks of conservative care, with symptoms still present at the latest visit. Exactly four weeks counts, and so does partial improvement.
- **NOT_MET when:** either of these holds.
  - The symptoms began less than four weeks before the request, so the care can't have lasted longer (Q9).
  - A quote says the symptoms resolved.
- **NOT_DOCUMENTED when:** either of these holds.
  - No care is mentioned, however long the symptoms.
  - The care mentioned is shorter than four weeks, while the symptoms are longer. Care may exist elsewhere.
- **NEEDS_JUDGMENT when:** the patient's report and the source record contradict.
- **Examples:**
  - "Completed four weeks of physical therapy (8 visits) and daily home exercise without improvement." SUPPORTS/ENTAILED: `MET` (PC-10, exactly four weeks).
  - "Started physical therapy last week and has had one session so far." REFUTES/NOT_ENTAILED: `NOT_DOCUMENTED` (PC-08, the near-miss; acceptance criterion 4 holds, because C2 isn't `MET`).
  - "...presenting with two weeks of constant low back pain..." REFUTES/ENTAILED: `NOT_MET` (PC-03).
- **Authority:** LCD L34220, "the patient has not responded to a reasonable trial of conservative management lasting at least four weeks". ACR: *(a person fills this in)*.

### C15.aggressive_treatment: disc disease and aggressive treatment   (type: OBJECTIVE)
- **Claim:** Either the MRI is not being used to evaluate uncomplicated degenerative disc disease or a herniated disc, or a surgical intervention or other aggressive treatment, such as an intervertebral joint injection, is under consideration.
- **The presumption** (Decided). Without a red flag, an MRI for low back pain or sciatica is taken as evaluating disc disease or a herniated disc, unless the chart names another purpose. Nothing is cited for that half.
- **MET when:** either of these holds.
  - The physician has surgery, or another aggressive treatment such as a spinal or epidural injection (Q14), under consideration: a referral, a plan, or a decision that waits on the MRI.
  - The chart names another purpose: a red flag, or another named condition. Cite it.
- **NOT_MET when:** there is no red flag and no other purpose, and a quote says surgery and injections are not under consideration.
- **NOT_DOCUMENTED when:** there is no red flag and no other purpose, and the chart doesn't say whether surgery or an injection is being considered.
- **NEEDS_JUDGMENT when:** the patient raises an option the physician only records (Q13).
- **Examples:**
  - "Patient asks about an epidural injection; will discuss after imaging." SUPPORTS/ENTAILED: `MET` (PC-08).
  - "Discussed referral to spine surgery for possible microdiscectomy; MRI needed first." SUPPORTS/ENTAILED: `MET` (PC-09).
  - "She does not want surgery or injections under any circumstances." REFUTES/ENTAILED: `NOT_MET` (PC-07).
- **Limitation.** Stage 2 sees only the either/or claim (D-009), and the presumed first half isn't in the chart. So the model may not confirm a quote that rules surgery out as refuting the claim. The case then reads `NEEDS_JUDGMENT` and escalates, which is the same outcome as `NOT_MET`.
- **Authority:** LCD L34220, "A lumbar MRI used to evaluate uncomplicated degenerative disc disease or herniated nucleus pulposus is not considered medically necessary when a surgical intervention or other aggressive treatment (e.g. intervertebral joint injection) is not under consideration." ACR: *(a person fills this in)*.

### C4.rf_trauma: trauma   (type: OBJECTIVE, red flag)
- **Claim:** The patient has had major trauma, or minor trauma while potentially osteoporotic.
- **MET when:** either of these holds.
  - Major trauma is documented: a high-energy mechanism such as a vehicle collision or a fall from height (Proposed).
  - Minor trauma is documented together with a risk: osteoporosis or osteopenia, long-term steroid use, or a prior fragility fracture (Q7).
- **NOT_MET when:**
  - a trauma denial ("No recent fall or trauma.", Q6);
  - a documented history-and-exam screen without trauma (Q4);
  - a stated non-traumatic onset, such as gardening or lifting;
  - minor trauma, with a quote that rules osteoporosis out. That quote is `REFUTES`/`ENTAILED`: once the trauma is documented as minor, only the second half of the claim is live.
- **NOT_DOCUMENTED when:** neither trauma nor the onset is mentioned, and there is no screen.
- **NEEDS_JUDGMENT when:** minor trauma is documented, and bone health is neither shown as a risk nor ruled out. A doubtful red flag goes to the nurse (D-021).
- **Examples:**
  - "No fever, weight loss, cancer history, trauma, or bladder or bowel changes." REFUTES/ENTAILED: `NOT_MET` (PC-07).
  - "No history of osteoporosis; DEXA in 2025 normal." REFUTES/ENTAILED: `NOT_MET`. In PC-10, the near-miss, the fall is real but minor.
  - "Low back pain began in May after moving furniture." REFUTES/ENTAILED: `NOT_MET` (PC-09, exertion, not trauma).
- **Authority:** LCD L34220, "Major trauma" / "Minor trauma in a potentially osteoporotic patient". ACR: *(a person fills this in, for "potentially osteoporotic")*.

### C5.rf_cancer_infection: cancer and infection   (type: OBJECTIVE, red flag)
- **Claim:** The patient has at least one of these: a history of cancer, fever, chills, unexplained weight loss, a recent bacterial infection, IV drug abuse, immune suppression, or pain that worsens when supine or at night.
- **MET when:** a listed item is documented as present, or a clinician documents a suspected tumor (decided).
- **NOT_MET when:**
  - a documented history-and-exam screen without these, even if some items go unmentioned (Q4);
  - "no red flags";
  - a plain-words denial of the item at issue ("Weight stable.").
- **NOT_DOCUMENTED when:** there is no screen and no mention of any item.
- **NEEDS_JUDGMENT when:** there is a contradiction, including a carried-forward negative that a later entry contradicts.
- **Examples:**
  - "No fever, no weight loss, no history of cancer, no bladder or bowel changes, no saddle anesthesia." REFUTES/ENTAILED: `NOT_MET` (PC-08).
  - "Concern for metastatic disease." SUPPORTS/ENTAILED: `MET` (a suspected tumor).
  - "PMH (carried forward): Hypertension. Hyperlipidemia. Osteoarthritis of both knees." REFUTES/NOT_ENTAILED. In PC-09, the near-miss, a history that lists no cancer doesn't deny it on its own.
- **Limitation.** Stage 2 sees only the claim, and a partial screen doesn't name every item. So the model may say `NOT_ENTAILED`, and v0's leaf rule would then read the leaf `NEEDS_JUDGMENT` and escalate. Track C should settle this in C10.1, or the claim's wording should change in a later version.
- **Authority:** LCD L34220, from "History of cancer" through "Pain that worsens when supine or at night", and "suspected tumor" in the red-flag sentence. ACR: *(a person fills this in)*.

### C6.rf_neurologic: neurologic signs   (type: OBJECTIVE, red flag)
- **Claim:** The patient has at least one of these: saddle anesthesia, recent onset of bladder dysfunction, a clinically significant or progressive neurologic deficit in the lower extremity, unexpected laxity of the anal sphincter, perianal or perineal sensory loss, clinically significant motor weakness, or other nerve root compromise.
- **MET when:** a clinician documents a listed item. Three of them need an objective sign (Decided): "other nerve root compromise", a "clinically significant or progressive" deficit, and nerve compression or "a major neurological problem". An objective sign is weakness, dermatomal sensory loss, a reflex change or a positive straight-leg raise.
- **NOT_MET when:**
  - a documented screen (Q4);
  - "Neurologic exam normal.";
  - intact strength and sensation, against radicular symptoms (Decided);
  - a denial of saddle numbness, which also covers perianal and perineal sensory loss (Q5).
- **NOT_DOCUMENTED when:** there is no exam and no screen.
- **NEEDS_JUDGMENT when:** there is a contradiction, or a documented deficit whose current state is unclear.
- **Examples:**
  - "Strength and sensation intact." REFUTES/ENTAILED: `NOT_MET` (PC-08).
  - "low back pain radiating down the left leg below the knee" SUPPORTS/NOT_ENTAILED. In PC-08, the near-miss, the leg pain is radicular but has no sign.
  - "Numbness in the left thigh that started after the fall has resolved." SUPPORTS/NOT_ENTAILED (PC-10, an earlier episode; the current exam decides).
- **Authority:** LCD L34220, from "Saddle anesthesia" through "Other nerve root compromise", and "herniated intervertebral disc with nerve compression, or a major neurological problem" in the red-flag sentence. ACR: *(a person fills this in, for the objective signs)*.

### C8.signed_order: the order   (type: OBJECTIVE)
- **Claim:** The MRI was ordered by the patient's attending or treating physician, and the order is signed and dated.
- **MET when:** an order for this MRI is signed and dated by the clinician whose note plans it (Q10).
- **NOT_MET when:** the signature is pending, or the order is unsigned or undated (Decided).
- **NOT_DOCUMENTED when:** there is no order in the record.
- **NEEDS_JUDGMENT when:** the order is signed by someone other than the treating physician, with a note (Proposed).
- **Examples:**
  - "MRI lumbar spine without contrast. Signed and dated 2026-08-31 by the ordering physician." SUPPORTS/ENTAILED: `MET` (PC-07).
  - "Order pended; awaiting physician signature." REFUTES/ENTAILED: `NOT_MET`.
- **Authority:** LCD L34220, "An attending/treating physician’s order is required for each test. The order must be properly signed and dated."

### C9.findings_documented: findings on record   (type: OBJECTIVE)
- **Claim:** The clinical record documents the clinical findings, and any relevant prior treatment, that support the need for the MRI.
- **MET when:** a clinician records findings, whether or not they make the MRI worthwhile (Decided). Findings include an exam, the clinician's history or assessment, a coded condition, or an unsigned order's indication (Proposed).
- **NOT_MET when:** the record states that no examination or assessment was done.
- **NOT_DOCUMENTED when:** only the patient's own report of symptoms is recorded, with no clinician finding.
- **Examples:**
  - "Neurologic exam normal." SUPPORTS/ENTAILED: `MET` (PC-07), even though the findings argue against the MRI.
  - "Condition: Weakness of muscle of lower limb" SUPPORTS/ENTAILED: `MET` (a coded condition).
  - "he notes weakness" SUPPORTS/NOT_ENTAILED: the patient's own report (the near-miss).
- **Authority:** LCD L34220, "The clinical findings and relevant prior treatment that support the need for the MRI must be documented in the MRI report or clinical record".

### C10.treatment_change: what the MRI decides   (type: OBJECTIVE)
- **Claim:** The referring physician's record documents a diagnosis or treatment change under consideration that depends on the MRI findings.
- **MET when:** the referring record names a diagnosis, or a treatment decision, that waits on the MRI.
- **NOT_MET when:** the record says the findings won't change the plan.
- **NOT_DOCUMENTED when:** either of these holds.
  - The record states no reason for the MRI.
  - The plan depends on something other than the MRI.
- **NEEDS_JUDGMENT when:** the patient's interest is only recorded (Q13).
- **Examples:**
  - "Patient asks about an epidural injection; will discuss after imaging." SUPPORTS/ENTAILED: `MET` (PC-08).
  - "Discussed that imaging findings would not change the treatment plan; patient still requests the study." REFUTES/ENTAILED: `NOT_MET` (PC-07).
  - "If no improvement, would consider referral to spine surgery." SUPPORTS/NOT_ENTAILED: `NOT_DOCUMENTED`. That's the near-miss: the plan depends on the course, not on the MRI.
- **Authority:** LCD L34220, "The medical record of the referring physician must support a contemplated diagnosis or treatment change derived from the MRI findings."

### C12.first_lumbar_mri: first lumbar MRI   (type: OBJECTIVE)
- **Claim:** The patient has not had a previous lumbar MRI.
- **MET when:** a quote says there has been no prior lumbar MRI ("No prior lumbar imaging.").
- **NOT_MET when:** a prior lumbar MRI is documented. C13 then decides.
- **NOT_DOCUMENTED when:** the chart says nothing about a prior lumbar MRI (Decided).
- **Examples:**
  - "known multilevel degenerative disc disease on X-ray from 2024" REFUTES/NOT_ENTAILED. In PC-07, the near-miss, the prior imaging is an X-ray, not an MRI.
  - Silence on prior imaging: `NOT_DOCUMENTED` (all ten paper cases).
- **Authority:** LCD L34220, "Normally only one lumbar MRI is sufficient to diagnose the patient's condition."

### C13.repeat_mri_needed: repeat MRI   (type: JUDGMENT)
- **Claim:** The documentation shows that comparing a new lumbar MRI with the previous one is needed to make a more definitive treatment decision.
- **Always `NEEDS_JUDGMENT`,** with no note. Mark its quotes (the stated reason for a comparison), because the nurse sees them. The case escalates whenever it depends on this leaf (acceptance criterion 6).
- **Authority:** LCD L34220, "a second lumbar MRI, for the same patient, may be allowed providing the documentation indicates that comparative test results were needed to make a more definitive treatment decision". ACR: *(a person fills this in)*.
