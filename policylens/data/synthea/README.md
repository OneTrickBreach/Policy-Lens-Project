# Synthea LBP modules (B6.1)

- `lbp_mri.json` and `lbp_background.json` are **built** by `build_modules.py`; never edit them by hand. A test fails when they differ from the builder.
- `run.py` generates the cohort under `data/synthea/output/` (git-ignored) and checks it.
- `cohort.py` recomputes every patient's facts from their bundle.
- Design: [`docs/specs/synthea-lbp-module.md`](../../../docs/specs/synthea-lbp-module.md).

```bash
uv run python -m policylens.data.synthea.build_modules   # after changing the builder
uv run python -m policylens.data.synthea.run              # ~1 minute, 600 patients
```

**Synthea v4.0.0**, released 2026-03-05, runs on Java 17. Its jar (`synthea-with-dependencies.jar`, 201 MB) has SHA-256 `ed43c20ad40ba5c3bc724503a5af032715fe3c491620b766148e7c2361e6ecc1`. It goes in `.cache/synthea/v4.0.0/`, and `run.py` refuses any other jar.

## Codes

Every code was checked on 2026-10-30:
- **SNOMED CT** on HL7's public terminology server, `tx.fhir.org` (International Edition 2025-02-01), with `CodeSystem/$lookup`: the display matches and the concept is active.
- **RxNorm and LOINC** on the same server.

Codes marked "Synthea" are also used by Synthea's own bundled modules. No CPT code is used anywhere (AMA license); a test checks the modules for it.

| Use | System | Code | Display |
|---|---|---|---|
| Episode | SNOMED | 279039007 | Low back pain |
| Episode, radicular | SNOMED | 23056005 | Sciatica |
| Encounters | SNOMED | 185345009 / 185389009 / 185387006 | Encounter for symptom / Follow-up visit / New patient consultation (Synthea) |
| Pain score | LOINC | 72514-3 | Pain severity - 0-10 verbal numeric rating [Score] - Reported (Synthea) |
| PT referral | SNOMED | 308447003 | Referral to physiotherapist |
| PT course | SNOMED | 773513001 | Physiotherapy care plan (Synthea) |
| PT visit | SNOMED | 91251008 | Physical therapy procedure (Synthea; PLAN.md §9.2) |
| Home exercise | SNOMED | 229075007 | Home exercise program |
| NSAIDs | RxNorm | 197806 / 198014 / 311486 | ibuprofen 600 MG / naproxen 500 MG / meloxicam 7.5 MG Oral Tablet |
| PRN analgesic | RxNorm | 313782 | acetaminophen 325 MG Oral Tablet (Synthea) |
| Surgery considered | SNOMED | 763251001 | Referral to spinal surgeon |
| Injection considered | SNOMED | 183868005 | Referral to back pain clinic |
| The MRI order | SNOMED | 183832000 | Referral for magnetic resonance imaging |
| Prior MRI | SNOMED | 241648005 | MRI of lumbar spine |
| Red flag: cancer history | SNOMED | 266987004 | H/O: malignant neoplasm |
| Red flag: trauma with osteoporosis | SNOMED | 64859006 + 1912002 | Osteoporosis (Synthea) + Fall |
| Red flag: neuro deficit | SNOMED | 1137412000 | Weakness of muscle of lower limb |
| Red flag: cauda equina | SNOMED | 449813001 + 267064002 | Numbness of saddle area + Retention of urine (Synthea) |
| Red flag: infection | SNOMED | 386661006 / 228388006 / 38013005 | Fever (Synthea) / Intravenous drug user / Immunosuppression |
| Red flag: weight loss, night pain | SNOMED | 422868009 / 36163009 | Unexplained weight loss / Night pain |
| Background: other-site PT | SNOMED | 307731004 / 125601008 | Injury of tendon of the rotator cuff of shoulder / Injury of knee (Synthea) |
| Background: other-site injection | SNOMED | 301877006 / 428906001 | Injection of steroid into knee joint / hip joint |
| Background: nocturia | SNOMED | 266569009 + 139394000 | Benign prostatic hyperplasia + Nocturia |
| Background: resolved UTI | SNOMED | 68566005 | Urinary tract infectious disease |
| Background: skin lesion | SNOMED | 92384009 + 35646002 | Benign neoplasm of skin + Excision of lesion of skin |
| Background: weight management | SNOMED | 718361005 | Weight management program (Synthea) |
| Background: resolved influenza | SNOMED | 6142004 | Influenza |
| Background: minor fall | SNOMED | 1912002 + 1290953004 | Fall + Plain X-ray of spine and pelvis (Synthea) |

**One code caught by checking.** I had first guessed 2690005 for "MRI of lumbar spine". It is "MRI of pelvis"; the right code is 241648005.

## What the run showed (2026-10-30, seeds 20261030 and 20261031)

- **The checks.** 600 patients; all 19 rates fall inside their Bonferroni-corrected Wilson intervals (`data/synthea/output/cohort_summary.json`).
- **Dates and ages.**
  - Onsets run from 2025-10-23 to 2026-05-25, and requests from 2025-10-26 to 2026-08-30.
  - Everyone in the older run is 65 or over at request, and everyone in the younger run 40 or over.
- **Determinism.** A second run gives byte-identical patient bundles, facts and summary. Only Synthea's hospital and practitioner bundles, and its metadata file, carry a timestamp in their names; nothing reads them.
- **Rendering notes for B6.2:**
  - **Synthea's own clinical notes.** Synthea also writes them, as `DocumentReference`. The renderer skips them, so they never compete with ours.
  - **Personal details.** The `Patient` resource holds generated names and addresses; only age and sex are rendered.
  - **NSAID end dates.** FHIR `MedicationRequest` carries no end date in Synthea's export. So the NSAID line gives the start date and status only, and the duration of conservative care comes from the PT line.
