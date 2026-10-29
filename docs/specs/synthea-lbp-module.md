# Synthea low-back-pain module (B5.1)

Stock Synthea has chronic low back pain only inside its opioid module and generates no lumbar imaging (PLAN.md §9.2). We add one small module, `policylens/data/synthea/lbp_mri.json` (Generic Module Framework JSON), that gives every patient one LBP episode ending in a lumbar MRI order. The order becomes the case's `PARequest` (B6.4). Raw Synthea output goes to `data/synthea/` (git-ignored) and is regenerated from the recorded seed (D-019). B6.1 builds the module; this page fixes what it must produce.

## What the module records

Synthea's record is the **ground truth of what happened**. Whether a fact is *documented* in a note is decided later, by the note generator and its injections (B6.3, `docs/difficulty-taxonomy.md`). So the module never models "undocumented" or "vague"; it only models care.

```
Initial
 └─ Guard: age ≥ 40 and date ≥ reference date − 12 months
     └─ LBP onset (Encounter + ConditionOnset)
         ├─ red-flag branch (20%) ── red-flag finding ── MRI-order encounter (0–14 days)
         └─ uncomplicated (80%)
             ├─ conservative care: PT, NSAID, home exercise, each with start and end dates
             ├─ prior lumbar MRI? (10%, 6–24 months before onset)
             ├─ follow-up encounter: surgery or injection considered? (70% yes)
             └─ MRI-order encounter
                 └─ Terminal
```

| Step | FHIR resources | Module attribute (internal only) |
|---|---|---|
| LBP onset | `Encounter`, `Condition` (low back pain; sciatica when radicular) | `lbp_onset`, `lbp_radicular` |
| Red flag | `Condition` or `Observation` for the finding; `Condition` for history (e.g. cancer) | `lbp_red_flag` = one of the types below |
| Conservative care | `Procedure` per PT visit, `MedicationRequest` (NSAID), `CarePlan` activity for home exercise | `lbp_pt_visits`, `lbp_pt_start`, `lbp_pt_end`, `lbp_nsaid_days`, `lbp_response` |
| Prior MRI | `ImagingStudy` (lumbar spine) | `lbp_prior_mri` |
| Treatment plan | `Encounter` with a reason | `lbp_aggressive_tx_considered` = surgery / injection / none |
| MRI order | `Encounter` (the ordering visit) | `lbp_mri_ordered_on` (becomes `requested_on`) |

Synthea does not export module attributes, so **every fact downstream code needs must be recoverable from the exported FHIR resources**. The attributes only steer the module's own branching. In particular, the MRI order is the ordering `Encounter`, identified by its reason code (or a `ServiceRequest`, if B6.1 finds GMF can emit one), and its date becomes `requested_on`. B6.4 builds the order document from it. A test in B6.1 checks that each attribute in the table can be recomputed from the bundle.

## Rates (cohort level; every rate is a module parameter, seeded)

| Parameter | Target |
|---|---|
| Red-flag branch | 20% |
| Red-flag type, within the branch | cancer history 30%; significant or progressive neuro deficit 25%; cauda equina signs (saddle anesthesia, new bladder dysfunction) 15%; infection risk (fever, IV drug use, immunosuppression) 10%; trauma with osteoporosis risk 10%; unexplained weight loss or night pain 10% |
| Conservative care duration (uncomplicated branch) | none 10%; under 4 weeks 25%; 4–6 weeks 25%; over 6 to 12 weeks 40% |
| Response to conservative care | no response 75%; partial 15%; resolved but recurred 10% |
| Radicular symptoms | 60% |
| Aggressive treatment considered | surgery 30%; injection 40%; none 30% |
| Prior lumbar MRI | 10% |

The under-4-week and no-care shares exist so that the conservative-care criterion has real `NOT_MET` and `NOT_DOCUMENTED` cases before any injection is applied. The difficulty taxonomy sets the injection rates on top of these.

## Cohort and the Medicare skew

- **At least 600 patients**, enough for ~520 cases (~120 gold, ~400 silver) plus regenerations.
- **The skew** comes from two seeded runs, both in the run script:
  - 480 patients aged 65–90 (80%);
  - 120 patients aged 40–64 (20%), so age strata exist for B11.1.
- **The run script** (`policylens/data/synthea/run.sh`, or a `.py` wrapper) records:
  - the Synthea release (pinned by version and jar SHA-256);
  - the seeds (`-s`, `-cs`), population (`-p`), age ranges (`-a`) and reference date (`-r`);
  - the local module directory (`-d`), with FHIR R4 export only.

  It writes `data/synthea/run_config.json` next to the output. Every path in it is quoted, because the repo path has spaces.
- **Downloads.** Synthea runs on Java 11+; Java 17 is already installed on the Track B machine. The Synthea jar is a download: ask before it.

## Codes

- **Code systems.** SNOMED CT, LOINC and RxNorm only, as Synthea uses them. **No CPT codes or descriptors** (AMA license, PLAN.md §7.2). The MRI is the internal code `lumbar_spine_mri` in the case, and a SNOMED procedure concept in FHIR.
- **Codes from PLAN.md §9.2:** chronic low back pain `278860009` and physical therapy `91251008`.
- **Everything else is looked up and checked in B6.1**, against Synthea's own modules and the SNOMED browser, then listed in the module's README. Nothing is guessed here. That covers low back pain, sciatica, each red-flag finding, the NSAIDs (RxNorm), the lumbar MRI procedure and the imaging study.

## Determinism and checks (B6.1 "done when")

- The same Synthea release, seeds and config give byte-identical bundles. A test runs the script twice on a 5-patient cohort and compares hashes (marked `slow`, so CI skips it when Java is missing).
- A cohort summary (`data/synthea/cohort_summary.json`, git-ignored, with a committed copy in the PR text) reports the realized rates against the targets above. Every rate must fall within ±5 points of its target at n=600.
- Every patient has exactly one MRI-order encounter.

## Fallback (PLAN.md §3)

If the module can't produce a usable cohort, the fallback replaces it: hand-authored FHIR bundles with the same attributes, for a smaller cohort. The originator is told in writing within one working day. Downstream code (B6.2–B6.4) reads only FHIR resources, so it doesn't change.
