# Synthea low-back-pain module (B5.1)

**Status (Nov 7):** Built (B6.1): 600 patients from Synthea v4.0.0 (pinned jar), seeds 20261030 and 20261031 (Oct 30); all 19 rates fall inside their intervals.

Stock Synthea has chronic low back pain only inside its opioid module and generates no lumbar imaging (PLAN.md §9.2). We add one small module, `policylens/data/synthea/lbp_mri.json` (Generic Module Framework JSON), that gives every patient exactly one LBP episode ending in a lumbar MRI order. The order becomes the case's `PARequest` (B6.4). Raw Synthea output goes to `data/synthea/` (git-ignored) and is regenerated from the recorded seed (D-019). B6.1 builds the module; this page fixes what it must produce.

## What the module records

Synthea's record is the **ground truth of what happened**: which red flag, how many PT visits, whether surgery is planned. Whether a fact is *documented* is decided later, by the note generator and its injections (B6.3, `docs/difficulty-taxonomy.md`).
- **The module never produces `NOT_DOCUMENTED`.** Every resource of the episode is rendered into every case (below), so a fact the record carries is always documented. `NOT_DOCUMENTED` applies only to facts no resource carries (`docs/difficulty-taxonomy.md`). Undocumented conservative care exists only in the PT-missing copies (`docs/specs/pt-missing-copies.md`).

GMF only simulates forward in time, so every step is placed after the one before it, and each gap is an explicit `Delay`:

```
Initial
 └─ Guard: date ≥ HISTORY_START                       (absolute dates; see "Timing")
     └─ choose branch: red flag (20%, and its type) or uncomplicated (80%)
         ├─ prior lumbar MRI (10%): Guard date ≥ ONSET_START − 24 months, Delay 0–18 months,
         │  ImagingStudy, so it falls in [ONSET_START − 24, ONSET_START − 6] months; then
         │  history (if any): Delay 0–4 months, history Condition
         │  no prior MRI: the same history step (Delay 0–4 months, history Condition)
         └─ Guard: date ≥ ONSET_START, then Delay 0–7 months, so onsets spread
             └─ LBP onset: Encounter + Condition; pain score
                 ├─ red flag: the presenting finding (for non-history types), then Delay 0–14 days,
                 │  then MRI-order encounter
                 └─ uncomplicated
                     ├─ Delay 0–14 days, then conservative care: PT referral and visits, NSAID
                     │  course, home exercise; mid-course pain score. In the "none" share, 40% get
                     │  a PT referral after onset and no visits (for NM-CONS-02, VD-01, NM-CONS-04)
                     ├─ order after care (85%): Delay 0–3 weeks, follow-up encounter (pain score;
                     │  surgery or injection referral, 70%), Delay 0–7 days, MRI-order encounter
                     └─ order during care (drawn within the under-4-weeks bucket, PT only): the
                        MRI-order encounter falls while the course is running, 1–7 days after a
                        visit, with its own pain score and the same optional referral (70%)
                         └─ Terminal
```

## Every fact lives in an exported resource

Red-flag *history* (a past cancer, osteoporosis) has to predate the episode, and GMF can't backdate. So the branch and the red-flag type are chosen before onset, and history conditions are emitted then, a delay before onset.

Synthea doesn't export module attributes. They only steer the module's own branching, so **every fact downstream code needs is written as a FHIR resource**. A B6.1 test recomputes each fact below from the bundle alone.

| Fact | FHIR resource | Notes |
|---|---|---|
| LBP onset, radicular or not | `Condition`: low back pain or sciatica, with `onsetDateTime` | radicular in 60% |
| Red flag | `Condition` (e.g. cancer history, osteoporosis) or `Observation` (e.g. temperature, weight change) | type in the rates table |
| PT | a PT referral `Procedure`, one `Procedure` per visit, and a `CarePlan` with a `period` for the course | the renderer writes the course as one summary line (below) |
| NSAID course | `MedicationRequest`, with dates | |
| Home exercise | a `CarePlan` activity | |
| Response to care | an `Observation` pain score (0–10) at onset (always 5 or more), mid-course and at the follow-up | no response: the follow-up is at most 2 points below onset. Partial: 3 or more points below onset, and above 2. Resolved: 2 or less. Resolved but recurred: 2 or less mid-course, then no response at the follow-up |
| Surgery or injection under consideration | a referral `Procedure` (to spine surgery, or for an epidural injection) at the follow-up | absent when "none" |
| Prior lumbar MRI | `ImagingStudy` | |
| MRI order | the ordering `Encounter`, identified by its reason; a `ServiceRequest` if B6.1 finds GMF can emit one | its date becomes `requested_on` |

- **Missed visits.** Synthea has no record of scheduled or missed visits. A note–record contradiction (`CONTRADICTION`) is therefore built by the generator: the note overstates what the PT summary line states.
- **Patients with no care** (the "none" share) get no response `Observation`.

## Rates (cohort level; every rate is a module parameter, seeded)

| Parameter | Target |
|---|---|
| Red-flag branch | 20% |
| Red-flag type, within the branch | cancer history 30%; significant or progressive neuro deficit 25%; cauda equina signs (saddle anesthesia, new bladder dysfunction) 15%; infection risk (fever, IV drug use, immunosuppression) 10%; trauma with osteoporosis risk 10%; unexplained weight loss or night pain 10% |
| Conservative care duration (uncomplicated branch), measured as the renderer measures it: `floor((last − first).days / 7)` over the course's dated events | none 10%; under 4 weeks 25%; 4–6 weeks 25%; over 6 to 12 weeks 40% |
| Order during care | 40% of the under-4-weeks bucket, half of them within 7 days of the first PT visit. Durations are measured at the order date, so the bucket shares are unaffected, and the order encounter's pain score and referral count toward response and treatment-considered like a follow-up's |
| Response, among those with care | no response 75%; partial 15%; resolved but recurred 10% |
| Radicular symptoms | 60% |
| Aggressive treatment considered | surgery 30%; injection 40%; none 30% |
| Prior lumbar MRI | 10% |
| NSAID at the onset visit, red-flag branch | 40% (Phase 1 review: red-flag cases must not all share one status pattern) |

The none and under-4-week shares give the conservative-care criterion real `NOT_MET` facts. In the gold and silver pools the rendered record always documents conservative care that happened; its `NOT_DOCUMENTED` cases are the PT-missing copies (B10.1).

## Background facts (for the near-miss templates)

Each template in `docs/difficulty-taxonomy.md` may be planted only when the record is in its required state, so the module also generates the background those states need. Each is emitted in the pre-onset segment (between `HISTORY_START` and onset) and rendered like any other resource. The generator checks the state before planting (B6.3).

**Every patient, every partition, the same rates.** Background facts come from a second module, `policylens/data/synthea/lbp_background.json`. Synthea runs it alongside the episode module, so its timers never delay the episode's states (in particular the prior-MRI window). It finishes before `ONSET_START`.

Every patient gets the same background rates whatever their partition, so records don't differ by partition. The partition rule covers the note phrasings that are planted, not rendered structured lines: a rendered resource isn't a template.

| Background fact | FHIR resource | Rate | Used by |
|---|---|---|---|
| PRN analgesic order (acetaminophen) | `MedicationRequest`, as needed | 30% | `NM-CONS-07` |
| NSAID drug and start season vary | `MedicationRequest` (ibuprofen, naproxen or meloxicam) | all NSAID courses | `VD-04`, `VD-06`, `VD-09`, `NM-CONS-03` |
| PT course for another body part (shoulder, knee) | `Procedure` + `CarePlan` with another reason | 10% | `NM-CONS-05` |
| Injection at another site (hip, knee) | `Procedure` | 10% | `NM-TX-02` |
| Earlier back episode with care, ≥ 1 year before onset | `Condition` (resolved) + `Procedure` | 10% | `NM-CONS-06` |
| Spine-surgery consult ≥ 1 year before onset, not a candidate | `Encounter` + `Procedure` | 5% | `NM-TX-03` |
| Nocturia or BPH, onset ≥ 1 year before the episode | `Condition` | 15% of men | `NM-RF-05` |
| Resolved UTI | `Condition` (resolved) | 8% | `NM-RF-09` |
| Benign skin lesion removed | `Condition` + `Procedure` | 10% | `NM-RF-01` |
| Intentional weight loss | a weight-management `CarePlan` (dieting), with no weight `Observation`s, so a rendered weight drop can never read as unexplained weight loss | 5% | `NM-RF-04` |
| Resolved influenza | `Condition` (resolved); no temperature `Observation`, so no rendered fever can read as a current red flag | 10% | `NM-RF-06` |
| Minor fall with negative imaging, no osteoporosis | `Encounter` + imaging `Procedure` | 8% (uncomplicated branch only) | `NM-RF-02` |

None of these is a red flag. Each is drawn independently and seeded, and the cohort summary reports them with the other rates. Family history isn't modeled; `NM-RF-08` is a document-only fact.

**Interference from stock modules.** Synthea's other modules (cancer, osteoporosis, injuries, opioids and drug use, among others) give patients the very conditions that count as red flags. The opioid module also adds its own chronic LBP condition.
- **Restrict the modules.** B6.1 runs a restricted module set: our module plus what Synthea needs to build a patient, using its module filter. B6.1 checks which modules that still runs.
- **Red flags from history.** Our module branches on existing conditions: any patient who already carries a red-flag condition takes the red-flag branch, with that condition as the flag.
- **One episode each.** The cohort summary checks that every patient has exactly one LBP episode and one MRI order.

## Cohort and the Medicare skew

- **At least 600 patients**, enough for ~520 cases (~120 gold, ~400 silver) plus regenerations.
- **Partitions are drawn after the run, before any note.** `data/splits.py` (B6.4) draws each patient's partition by a seeded random draw. It is stratified by red-flag branch, and the patient is the unit (PLAN.md §9.4). The draw happens after Synthea and before any note is generated or read.
  - **Sizes:** train 120, validation 80, dev-test 80, holdout 240. The margin of about 80 spare patients (600 run, 520 needed) covers rejected generations.
- **The skew** comes from two seeded runs:
  - 480 patients aged 66–90 (80%);
  - 120 patients aged 41–64 (20%), so age strata exist for B11.1.

  The ages are at the reference date, and every onset and request falls within the 12 months before it. So the older run is 65 or over at the request (Medicare age), and the younger run is 40 or over at onset, with no age guard. B11.1 reports strata by age at the request.

  The two runs use different seeds and separate output directories, and the script checks that patient IDs are unique across them.
- **The run script** (`policylens/data/synthea/run.py`) records everything in `data/synthea/run_config.json`:
  - the Synthea release, pinned by version and jar SHA-256;
  - the seeds (`-s`, `-cs`), population (`-p`), age ranges (`-a`) and reference date (`-r`);
  - the local module directory (`-d`), and the module filter;
  - the timing values below, with FHIR R4 export only.

  It quotes every path, because the repo path contains spaces.
- **Java.** Current Synthea releases need Java 17; it is installed on the Track B machine. The Synthea jar is a download, so ask before fetching it.

## Timing

- **Fixed dates.** GMF's `Date` guard takes absolute dates, so the run script writes them into the copy of the module it runs, and records them.
- **`ONSET_START` = 2025-10-23,** the effective date of LCD L34220 version 40. Every episode, and so every request, falls under the pinned policy version.
- **`HISTORY_START` = `ONSET_START` − 30 months,** so red-flag histories and prior MRIs predate the episode.
- **The reference date (`-r`) = 2026-10-15,** the day the cohort ends.
- **The longest path after `ONSET_START`:**
  - 7 months of spread;
  - 14 days until care starts;
  - 12 weeks of care, plus a 3-week gap;
  - a 7-day order delay.

  That comes to about 11.2 months, so the last request falls around 2026-09-28, before the reference date. A patient whose order would fall after the reference date, or before `ONSET_START`, is a module bug, and the cohort summary fails on it.

## Rendering (B6.2)

Every FHIR resource of the patient's episode and background is rendered into the case, by `policylens/fhir/render.py`: deterministic, versioned and byte-identical (D-015). Each rendered resource becomes a `Document` of kind `fhir_resource` with `renderer_version` set.

**One line per PT course (Track C's request, Oct 30).**
- **The line.** The renderer writes each PT course as one line: the course's reason (body part and episode), then the session count, the start and end dates, and the duration in weeks. For example, "PT for low back pain: 12 sessions, Aug 1 to Sep 12, 2026, 6 weeks". The reason keeps a shoulder course or an earlier back episode from reading as this episode's care.
- **Where it lives.** The line is the first line of the course's `CarePlan` document.
- **The fields:**
  - the count is the number of PT visit `Procedure`s in the course;
  - the dates are the first and last visit;
  - the weeks are `floor((last − first).days / 7)`.
- **Formatting.**
  - A course that crosses a year gives both years: "Dec 15, 2025 to Jan 30, 2026".
  - One visit gives "1 session, Aug 1, 2026, 0 weeks".
- **Other courses.** Synthea's `MedicationRequest` carries no end date, so an NSAID line gives the drug, its start date and its status only. The duration of conservative care comes from the PT line (B6.1 finding, `policylens/data/synthea/README.md`).
- **Why one line.** It gives every temporal criterion a single span that states the duration, so a citation never has to add up separate visit documents.

**B6.2 test plan:**
- **Determinism:** the same bundle renders byte-identically, twice and across processes.
- **PT summary:** for fixture bundles, and in a sweep over the generated cohort, parse each PT summary line and check its count, dates and weeks against the course's visit `Procedure`s. The edge cases are one visit, a year boundary, and exact 7-day multiples.
- **Offsets:** every rendered `Document` passes `Document` validation (NFC, LF). Its owner ID includes the renderer version (`<case_id>-<resource ref>-r<version>`), so its `document_id` changes when `renderer_version` does (D-015), even if the text doesn't.
- **Snapshot:** a golden-file test on a fixture bundle, so a format change is a reviewed diff.

## Codes

- **Code systems.** SNOMED CT, LOINC and RxNorm only, as Synthea uses them. **No CPT codes or descriptors** (AMA license, PLAN.md §7.2). The MRI is the internal code `lumbar_spine_mri` in the case, and a SNOMED procedure concept in FHIR.
- **No CPT check.** A B6.1 test fails if any exported bundle contains the CPT system URI.
- **Codes from PLAN.md §9.2:**
  - chronic low back pain, `278860009`, used only for episodes longer than 12 weeks;
  - physical therapy, `91251008`.
- **Everything else was looked up and checked in B6.1** on HL7's terminology server (`tx.fhir.org`) and against Synthea's own modules. It is listed with its source in `policylens/data/synthea/README.md`. That covers:
  - low back pain and sciatica;
  - each red-flag finding;
  - the pain score (LOINC);
  - the NSAIDs (RxNorm);
  - the referrals;
  - the lumbar MRI procedure and the imaging study.

## Determinism and checks (B6.1 "done when")

- **Determinism.** The same Synthea release, seeds and config give byte-identical bundles. The run is single-threaded. A test runs a 5-patient cohort twice and compares hashes. It is skipped, not failed, when `java` or the jar is absent (`skipif`), so CI runs without it.
- **Cohort summary.** `data/synthea/cohort_summary.json` is git-ignored; the PR text quotes its numbers. It reports each realized rate, computed from the FHIR resources rather than from module attributes, against its target. Each target must fall inside the realized rate's Wilson interval on that rate's own denominator (D-012), at 95% with a Bonferroni correction over the number of rates checked (about 20, so roughly 99.75% each). There is no fixed ±-point tolerance.
- **On a miss:** find the cause in the module and fix that parameter or transition, then rerun with the **same** seed. Changing the seed until a run passes is not allowed, and the PR says what was fixed.
- **Structure.** Every patient has exactly one LBP episode and one MRI-order encounter, dated between `ONSET_START` and the reference date.

## Fallback (PLAN.md §3)

If the module can't produce a usable cohort, the fallback replaces it: hand-authored FHIR bundles with the same resources as the table above, for a smaller cohort. The originator is told in writing within one working day. Downstream code (B6.2–B6.4) reads only FHIR resources, so it doesn't change.
