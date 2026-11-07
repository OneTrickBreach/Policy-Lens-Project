# FHIR canonical renderer (B6.2)

**Status (Nov 7):** Done. Renderer v2 (Oct 30) renders every case.

`policylens/fhir/render.py` turns one patient's Synthea bundle into the case's `fhir_resource` documents: one `Document` per rendered resource, in canonical text (D-015). Stage 1, stage 2 and the review report cite these texts exactly as they cite notes, so the renderer is a contract:
- **Deterministic.** The same bundle and request date always give byte-identical documents.
- **Versioned.** `RENDERER_VERSION` is set on every document and goes into its owner ID, so a format change changes every `document_id` (D-015, D-016).

```python
from policylens.fhir.render import render_case
docs = render_case(resources, case_id="c-0001", as_of=date(2026, 2, 17))  # list[Document]
```

## What is rendered

- **Only the episode and its background.** That means the resources whose codes `policylens/data/synthea/build_modules.py` emits: conditions, procedures, medication requests, care plans and the pain-score observations.
- **One patient document:** age at the request date and sex only. Names, addresses and identifiers are never rendered. They are synthetic, but look like personal data.
- **Not rendered:**
  - the output of Synthea's core modules: wellness encounters, vitals, immunizations, labs, claims and its own `DocumentReference` notes;
  - encounters, whose content is in the resources they hold.

  Body-weight vitals in particular would let a weight trend read as a red flag.
- **As of the request date.** Nothing dated after `as_of` (the MRI order's date) is rendered. Every status is computed as of that date, not taken from the export: the export records each resource's status at the end of the simulation. So a condition is "resolved" only if it resolved by `as_of`, and a care plan is "ongoing" if it hadn't ended by then.

## Formats

Each document is one resource. Lines are separated by `\n`, and every date is ISO `YYYY-MM-DD` except in the PT summary line.

| Resource | Text |
|---|---|
| Patient | `Patient: 74-year-old male.` |
| Condition | `Condition: Sciatica (SNOMED 23056005).` / `Onset: 2026-01-03.` / `Status: active.` or `Status: resolved on 2024-03-10.` |
| History finding (`H/O: …`) | `Condition: H/O: malignant neoplasm (SNOMED 266987004).` / `Recorded: 2023-05-22.` / `Status: past history.` |
| Procedure | `Procedure: Referral to spinal surgeon (SNOMED 763251001).` / `Date: 2026-02-10.` / `Reason: Low back pain.` (when present) |
| MedicationRequest | `Medication: naproxen 500 MG Oral Tablet (RxNorm 198014).` / `Prescribed: 2026-01-07.` / `Dosage: twice daily.` (read from `dosageInstruction`: as needed, or once to four times daily; any other shape is an error, never a guess) / `Reason: Low back pain.` |
| Pain score | `Pain severity, 0-10 (reported): 7.` / `Date: 2026-01-03.` (rounded half up to an integer) |
| Weakness exam result (D-037) | `Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit.` / `Date: 2026-03-19.` A local code (`urn:policylens:exam`), added by code after the notes (`docs/specs/record-extras.md`) and rendered with `render_resource` |
| PT care plan | the **summary line** first, then `Care plan: Physiotherapy care plan (SNOMED 773513001).` / `Started: 2026-01-07.` / `Ended: 2026-02-04.` or `Ongoing as of 2026-01-20.` / `Activities: Physical therapy procedure; Home exercise program.` / `Reason: Low back pain.` |
| Other care plan | the same, without the summary line |

**The PT summary line** (Track C's request, Oct 30):
- **Format:** `PT for <reason, lower case>: <n> session(s), <first> to <last>, <weeks> week(s)`. For example, "PT for low back pain: 12 sessions, Aug 1 to Sep 12, 2026, 6 weeks".
- **The sessions** are the PT visit procedures that cite the plan's condition, dated within the plan's period and on or before `as_of`.
- **The weeks** are `floor((last − first).days / 7)`, the same measure the module's duration buckets use.
- **Dates:**
  - in the same year: "Aug 1 to Sep 12, 2026";
  - across a year: "Dec 15, 2025 to Jan 30, 2026";
  - one visit: "1 session, Aug 1, 2026, 0 weeks".
- **Medication duration.** Synthea's medication requests carry no end date, so no medication line states a duration. The PT line is where the duration of conservative care is cited.

**Document IDs.**
- **Owner ID:** `<case_id>-<ResourceType>-<resource id>-r<RENDERER_VERSION>`.
- **Source:** `<ResourceType>/<resource id>`.
- **Order:** documents are sorted by (date, resource type, resource id).

**Versions.** v2 (Oct 30) renders history findings as history. The weakness exam result (Nov 1) is a new format; every existing one renders as before, so it stays v2 and no document ID changes. v1 printed `Status: active` for them, because they have no end date, and a generated note then called a cancer history active cancer.

## Tests

- **Determinism.**
  - The same bundle renders byte-identically, twice and in a fresh process.
  - The output doesn't depend on the order of the bundle's resources.
- **The PT summary line.**
  - Hand-built courses cover the edge cases: one visit, a year boundary, exact 7-day multiples, a plan still open at `as_of`, and visits after `as_of`.
  - A sweep over a generated cohort parses every PT summary line and checks its count, dates and weeks against the visit procedures. It runs when the cohort output exists, and is skipped otherwise.
- **Nothing after `as_of`,** and statuses as of `as_of`.
- **No personal details.** No name, address or identifier from `Patient` appears in any document.
- **Documents.**
  - Every document validates as a `Document` (NFC, LF, hash, `renderer_version` set).
  - Changing `RENDERER_VERSION` changes every `document_id`.
- **Golden file.** A golden-file snapshot of one fixture bundle's rendering, so a format change is a reviewed diff.
