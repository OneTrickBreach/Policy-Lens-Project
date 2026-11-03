# D-043: Code, not the NLI model, reads a dated onset against the request date on temporal leaves

- **Status:** Accepted (Nov 2).
  - Track A asked for it on Nov 2, as the rubric steward: "stage 2 will need the request date for C2, in the hypothesis or as a structural date check".
  - Track A then agreed to the check in code, with its own record, and gave three asks so that it matches the rubric. All three are built (under Decision).
- **Date:** 2026-11-02
- **Decided by:** Track C

## Context
- **The rule.** Rubric v1 (Q9), and Track A's Nov 2 call: a dated onset, coded or narrative, settles C2's four-week rule against the case's request date. An onset under four weeks before the request makes C2 `NOT_MET`. Silver cites the episode's rendered condition ("Condition: Sciatica …" / "Onset: <date>.") as C2's refutation in 62 of 160 train and validation labels.
- **Neither stage could read it.** Until now no prompt or verifier saw the request date.
  - In the Nov 2 pipeline run on 40 silver validation cases (`…-reordered`), extraction cited no onset line for C2, and silver reads 14 of those 40 as `NOT_MET`.
  - Had extraction cited one, DeBERTa would have had to subtract dates it wasn't given.

## Decision
- **Stage 2 (`support-v1`).** On a `TEMPORAL` leaf (C2 in tree v1), a stage-1-verified span is read by code rather than the model when it meets all three conditions:
  - it holds the episode's onset date;
  - every day that date could mean is 0 to 27 days before `requested_on`;
  - the onset belongs to the episode (`verify/temporal.py`).
- **What the code concludes.** The claim is false, so a `REFUTES` span is `ENTAILED` (score 1.0) and a `SUPPORTS` span is `CONTRADICTED` (score 0.0). The verifier is `onset-date-check@support-v1`, so the review report shows that a rule settled the quote, as Track A asked. Every other span goes to the NLI model as before.
- **Ask 1: onset dates only.** A date counts only when the quote gives it as when the symptoms began, and it must be in the cited text:
  - **Coded:** a rendered FHIR Condition whose `Condition:` line names low back pain, sciatica, lumbar or radicular pain, with the date on its `Onset:` line.
  - **Narrative:** the episode or "symptoms", then the date, in one sentence or line. Between them comes "began" or "started" right after it ("low back pain that began on …"), "onset" ("sciatica, onset …", "onset of back pain: …"), or "since" ("symptoms since …").
  - **What never counts:** visit, order, imaging, PT and medication-start dates, other conditions' onsets, and dates in another sentence. "Back pain treated with meloxicam, started on <date>" is care, and care shorter than four weeks is `NOT_DOCUMENTED`, not `NOT_MET`.
- **Ask 2: exactly four weeks is enough** (rubric C2). `NOT_MET` applies only under 28 days. The tests pin 27 days (refutes) and 28 (doesn't).
- **Ask 3: vague dates.**
  - A month and year ("since November 2025") is read as its first day, so it settles C2 only if every day of that month would.
  - Anything vaguer ("early this year") isn't read as a date, so the verifier reads the quote as before.
  - A date after the request date settles nothing.
- **An older onset settles nothing alone.** Four weeks of care with symptoms still present needs its own quote (call 3), so the code says nothing about an onset of four weeks or more.
- **Extraction (`extract-v3`)** gets the request date at the top of its prompt, plus one rule: read every date and duration as of that day.
- **Code also cites the onset (pipeline-v2, Nov 3).** The extractor never cited one on its own, even with the request date and with the record among C2's passages (`docs/failure-taxonomy.md`, F-006).
  - So each reading gets a `REFUTES` citation, for each temporal leaf, of every record or sentence holding the episode's onset under four weeks before the request.
  - A coded record is quoted whole, its `Condition:` line with its `Onset:` line, so the quote names the condition.
  - Stage 1 checks it like any citation, and the check above verifies it.
- **B0 v2** applies the same check (`onset_refutes`), so the baseline and the pipeline read the rule alike. It also reads care shorter than four weeks as saying nothing (`too_short: ignore`), per ask 1's reading of the rubric.

## Alternatives considered
- **The request date in the hypothesis** ("As of 2026-10-01, …"): DeBERTa doesn't subtract dates reliably. Card F2 also needs all four candidates to see the same pairs, and a code check works the same whichever of them wins.
- **Leave it to C10.3's fine-tune:** a learned model would still have to learn date arithmetic from a few hundred pairs, and a miss would be invisible.

## Consequences
- **When a coded onset disagrees with the narrative,** the rubric reads `NEEDS_JUDGMENT` (D-040, rule 5). The pipeline gets there only when the narrative quote is itself accepted: two accepted quotes of opposite stance aggregate to `NEEDS_JUDGMENT` (`decide/aggregate.py`).
  - A bare narrative duration ("back pain for three months") isn't `ENTAILED` for C2, since it shows neither the four weeks of care nor the symptoms still present (D-040).
  - So beside an accepted onset refutation, the leaf reads `NOT_MET` where the rubric reads `NEEDS_JUDGMENT`.
  - Both escalate (§5 rule 2), so no outcome changes. Track A noted this on Nov 2, as not blocking.
- **Card F2 compares the models** on the pairs the check leaves to them. The check is the same for every candidate.
- **The pipeline's runs before Nov 2** used `support-v0` and `extract-v2`. Their numbers stand as recorded, and the rerun is in `docs/status/C7.3-baseline-gate.md`.
- **The check is code, so tests pin it** (`tests/verify/test_temporal.py`). They cover:
  - each date form, and the 27- and 28-day boundary;
  - a month that is and isn't wholly within four weeks;
  - another condition's onset;
  - care, medication and visit dates;
  - a date outside the cited text.
- **Checked on train,** which it wasn't written from: across all 120 train cases, the check fires on exactly the 48 whose silver C2 label cites an onset refutation. It fires on no other case and misses none.
- **On the 40 silver validation cases** (`2026-11-03-pipeline-v1-validation-silver-onset-cited`):
  - it fires in exactly the 14 cases silver refutes by onset, and C2 reads `NOT_MET` in all 14;
  - C2's silver spans recalled went from 37/79 to 51/79.

  Outcomes didn't change, because other leaves still block approval (F-002, F-004).
