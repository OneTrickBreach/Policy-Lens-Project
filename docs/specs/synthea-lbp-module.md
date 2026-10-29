# Synthea low-back-pain module (B5.1)

Stock Synthea has chronic low back pain only inside its opioid module and generates no lumbar imaging (PLAN.md §9.2). We add one small module, `policylens/data/synthea/lbp_mri.json` (Generic Module Framework JSON), that gives every patient exactly one LBP episode ending in a lumbar MRI order. The order becomes the case's `PARequest` (B6.4). Raw Synthea output goes to `data/synthea/` (git-ignored) and is regenerated from the recorded seed (D-019). B6.1 builds the module; this page fixes what it must produce.

## What the module records

Synthea's record is the **ground truth of what happened**: which red flag, how many PT visits, whether surgery is planned. Whether a fact is *documented* is decided later, by the note generator and its injections (B6.3, `docs/difficulty-taxonomy.md`).
- **`NOT_DOCUMENTED` comes only from generator silence.** A patient with no conservative care in the record is a `NOT_MET` fact if a note says so. The module never produces `NOT_DOCUMENTED`.

GMF only simulates forward in time, so every step is placed after the one before it, and each gap is an explicit `Delay`:

```
Initial
 └─ Guard: date ≥ WINDOW_START                        (an absolute date; see "Timing")
     └─ choose branch: red flag (20%, and its type) or uncomplicated (80%)
         ├─ red-flag history types (cancer, osteoporosis): history Condition now
         ├─ Delay 0–6 months
         ├─ prior lumbar MRI (10%): ImagingStudy, then Delay 6–24 months
         │  otherwise: Delay 0–24 months, so onsets spread across the window
         └─ LBP onset: Encounter + Condition; pain score
             ├─ red flag: the presenting finding (for non-history types), then Delay 0–14 days,
             │  then MRI-order encounter
             └─ uncomplicated
                 ├─ conservative care: PT visits, NSAID course, home exercise; mid-course pain
                 │  score (for "resolved but recurred"); then Delay 0–3 weeks
                 ├─ follow-up encounter: pain score; surgery or injection referral (70%)
                 └─ Delay 0–7 days, then MRI-order encounter
                     └─ Terminal
```

## Every fact lives in an exported resource

Red-flag *history* (a past cancer, osteoporosis) has to predate the episode, and GMF can't backdate. So the branch and the red-flag type are chosen before onset, and history conditions are emitted then, a delay before onset.

Synthea doesn't export module attributes. They only steer the module's own branching, so **every fact downstream code needs is written as a FHIR resource**. A B6.1 test recomputes each fact below from the bundle alone.

| Fact | FHIR resource | Notes |
|---|---|---|
| LBP onset, radicular or not | `Condition`: low back pain or sciatica, with `onsetDateTime` | radicular in 60% |
| Red flag | `Condition` (e.g. cancer history, osteoporosis) or `Observation` (e.g. temperature, weight change) | type in the rates table |
| PT | one `Procedure` per visit, plus a `CarePlan` with a `period` for the episode | the `CarePlan` period gives the renderer (B6.2) one span that states the duration |
| NSAID course | `MedicationRequest`, with dates | |
| Home exercise | a `CarePlan` activity | |
| Response to care | an `Observation` pain score (0–10) at onset and at the follow-up, plus one mid-course for "resolved but recurred" | no response: the follow-up score is within 2 points of onset. Resolved: a score of 2 or less. Resolved but recurred: resolved mid-course, then back within 2 points of onset |
| Surgery or injection under consideration | a referral `Procedure` (to spine surgery, or for an epidural injection) at the follow-up | absent when "none" |
| Prior lumbar MRI | `ImagingStudy` | |
| MRI order | the ordering `Encounter`, identified by its reason; a `ServiceRequest` if B6.1 finds GMF can emit one | its date becomes `requested_on` |

- **Missed visits.** Synthea has no record of scheduled or missed visits. A note–record contradiction (`CONTRADICTION`) is therefore built from the visit count and the `CarePlan` period, by the generator, not by the module.
- **Patients with no care** (the "none" share) get no response `Observation`.

## Rates (cohort level; every rate is a module parameter, seeded)

| Parameter | Target |
|---|---|
| Red-flag branch | 20% |
| Red-flag type, within the branch | cancer history 30%; significant or progressive neuro deficit 25%; cauda equina signs (saddle anesthesia, new bladder dysfunction) 15%; infection risk (fever, IV drug use, immunosuppression) 10%; trauma with osteoporosis risk 10%; unexplained weight loss or night pain 10% |
| Conservative care duration (uncomplicated branch) | none 10%; under 4 weeks 25%; 4–6 weeks 25%; over 6 to 12 weeks 40% |
| Response, among those with care | no response 75%; partial 15%; resolved but recurred 10% |
| Radicular symptoms | 60% |
| Aggressive treatment considered | surgery 30%; injection 40%; none 30% |
| Prior lumbar MRI | 10% |

The none and under-4-week shares give the conservative-care criterion real `NOT_MET` facts. Its `NOT_DOCUMENTED` cases come from the generator.

**Interference from stock modules.** Synthea's other modules (cancer, osteoporosis, injuries, opioids and drug use, among others) give patients the very conditions that count as red flags. The opioid module also adds its own chronic LBP condition.
- **Restrict the modules.** B6.1 runs a restricted module set: our module plus what Synthea needs to build a patient, using its module filter. B6.1 checks which modules that still runs.
- **Red flags from history.** Our module branches on existing conditions: any patient who already carries a red-flag condition takes the red-flag branch, with that condition as the flag.
- **One episode each.** The cohort summary checks that every patient has exactly one LBP episode and one MRI order.

## Cohort and the Medicare skew

- **At least 600 patients**, enough for ~520 cases (~120 gold, ~400 silver) plus regenerations.
- **The skew** comes from two seeded runs:
  - 480 patients aged 65–90 (80%);
  - 120 patients aged 43–64 (20%), so age strata exist for B11.1.

  The ages are at the reference date, and onset can fall up to 36 months earlier. The lower bound of 43 keeps every onset at age 40 or over, without an age guard that would push orders past the reference date.

  The two runs use different seeds and separate output directories, and the script checks that patient IDs are unique across them.
- **The run script** (`policylens/data/synthea/run.py`) records everything in `data/synthea/run_config.json`:
  - the Synthea release, pinned by version and jar SHA-256;
  - the seeds (`-s`, `-cs`), population (`-p`), age ranges (`-a`) and reference date (`-r`);
  - the local module directory (`-d`), and the module filter;
  - the timing values below, with FHIR R4 export only.

  It quotes every path, because the repo path contains spaces.
- **Java.** Current Synthea releases need Java 17; it is installed on the Track B machine. The Synthea jar is a download, so ask before fetching it.

## Timing

- **Fixed dates.** GMF's `Date` guard takes absolute dates, so the run script computes `WINDOW_START` and writes it into the copy of the module it runs, and records it. The reference date is `-r`, the day the cohort "ends".
- **The longest path:**
  - a 6-month delay before the prior MRI;
  - the 24-month prior-MRI delay;
  - 12 weeks of care, plus a 3-week gap;
  - a 7-day order delay.

  That comes to about 34 months. `WINDOW_START` is set so that the longest path still ends before the reference date: reference date minus 36 months, as a margin. A patient whose order would fall after the reference date is a module bug, and the cohort summary fails on it.

## Codes

- **Code systems.** SNOMED CT, LOINC and RxNorm only, as Synthea uses them. **No CPT codes or descriptors** (AMA license, PLAN.md §7.2). The MRI is the internal code `lumbar_spine_mri` in the case, and a SNOMED procedure concept in FHIR.
- **No CPT check.** A B6.1 test fails if any exported bundle contains the CPT system URI.
- **Codes from PLAN.md §9.2:**
  - chronic low back pain, `278860009`, used only for episodes longer than 12 weeks;
  - physical therapy, `91251008`.
- **Everything else is looked up and checked in B6.1**, against Synthea's own modules and the SNOMED, LOINC and RxNorm browsers, then listed in the module's README. Nothing is guessed here. That covers:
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
- **Structure.** Every patient has exactly one LBP episode and one MRI-order encounter, dated on or before the reference date.

## Fallback (PLAN.md §3)

If the module can't produce a usable cohort, the fallback replaces it: hand-authored FHIR bundles with the same resources as the table above, for a smaller cohort. The originator is told in writing within one working day. Downstream code (B6.2–B6.4) reads only FHIR resources, so it doesn't change.
