# Datasheet: PolicyLens-LBP, synthetic lumbar MRI prior-authorization cases

**Status (Dec 9):** Drafted at B12.1 (Nov 28) from the committed records. Read 2 ran on Dec 4, by Track C (`evals/preregistration/read-2.md`); its results are reported in the final report. Every number below comes from a committed file, decision record, spec or logged run, and the source is named beside it. Nothing here comes from the holdout: its contents are described only through its freeze record and its specs (D-008). The disclosures at the end are the running list kept since Oct 29, plus the rows added here.

The format follows *Datasheets for Datasets* (Gebru et al.), as the proposal's Appendix B does. The signed specification's §3 (`docs/contract/spec.tex`, "Data") fixes the sources, the split sizes and the known gaps. This page records what was actually built.

## 1. Motivation

- **Why it exists.** PolicyLens decides whether a lumbar spine MRI request meets Medicare's policy, criterion by criterion, with verbatim chart quotes, and never denies (D-001). Testing that needs charts whose ground truth is known per criterion, including the hard cases: negations, vague durations, contradictions, facts that were never written down, and near-misses that look like support but aren't. No public dataset has prior-authorization charts labeled per criterion, and real charts would bring PHI. So the team built one.
- **Who built it.** The CS6170 AI Capstone team (Fall 2026). Track B (data and ground truth) built and stewards it; all three tracks labeled gold.
- **Funding.** None beyond course resources. Note generation was paid from the team's shared $10 OpenRouter budget (D-023).

## 2. Composition

**What a case is.** One `PARequest` (`policylens/schemas/`, PLAN.md §7): a synthetic patient's request for a lumbar spine MRI, as
- the patient's **rendered record**: every FHIR resource of the episode and its background, as deterministic text (renderer v2, D-015). Each `Patient` line gives only age and sex;
- **1–3 generated clinical notes** (a visit note, and possibly a PT progress note or a prior visit note);
- the **imaging order** and the record extras, written by code from two wording banks (D-034, D-036, D-037).

All text is NFC with LF line endings, and every quote is a character span into it (D-004, D-016).

**What each case carries beside it** (never inside the case):
- the generation record (`data/manifests/concept/<partition>.jsonl`): each concept's intended status and every planted span, with document, offsets, quote, role, injection and template ID;
- per-leaf injection manifests (`data/manifests/<partition>.jsonl`), mapped onto criteria tree v1 by `concept_map.v1.json`;
- labels: silver (by rule) or gold (by hand), per (case, criterion) of the 10 leaves of tree v1. Never case-level (D-007).

**How many.** 600 Synthea patients were generated, and 520 cases plus 42 adversarial copies were built from them.

| Partition | Gold cases | Silver cases | Cases | Committed |
|---|---|---|---|---|
| train | — | 120 | 120 | `data/cases/dev/train.jsonl` |
| validation | 40 | 40 | 80 | `data/cases/dev/validation.jsonl` |
| dev-test | 40 | 40 | 80 | `data/cases/dev/dev-test.jsonl` |
| holdout | 40 | 200 | 240 | frozen Nov 7 (§4) |
| **all** | **120** | **400** | **520** | |
| adversarial pool (from dev-test) | 42 copies (35 scored) | — | 42 | `data/cases/dev/adversarial.jsonl` |

Sources: `data/splits/assignment.v1.json` (`quotas`, `counts`), `docs/specs/cases-splits.md`, PLAN.md's status log. The assignment also holds spare patients for rejected generations: train 19, validation 12, dev-test 12, holdout 37.

**Who the patients are** (the 280 dev cases, from each case's rendered `Patient` line; computed for this page):

| Partition | 65+ female | 65+ male | Under 65 female | Under 65 male |
|---|---|---|---|---|
| train | 39 | 54 | 12 | 15 |
| validation | 30 | 33 | 10 | 7 |
| dev-test | 34 | 29 | 14 | 3 |
| **dev** | **103** | **116** | **36** | **25** |

- **Ages** run from 40 to 89 at the request. That's by design: two seeded runs, 480 patients aged 66–90 and 120 aged 41–64 at the reference date (`docs/specs/synthea-lbp-module.md`), so 78% of dev cases are 65 or over, as a Medicare policy calls for.
- **Sex** is Synthea's draw: 139 female and 141 male in dev.
- **Race and ethnicity are not in the cases.** The renderer writes age and sex only (`policylens/fhir/render.py`), and the cohort summary keeps neither (`policylens/data/synthea/cohort.py`). So no result can be stratified by race, though PLAN.md §11.1 planned that factor (§7).
- **No real person is in it.** There are no names, addresses or identifiers in any rendered text (`docs/specs/fhir-render.md`). Case IDs are opaque hashes (`lbp-` and 10 hex characters), and nothing in an ID says partition, pool or difficulty.

**Red flags.** The split is stratified by red-flag branch at the module's 20% rate. In dev, 24 of 120 train cases, 16 of 80 validation cases and 16 of 80 dev-test cases are on the red-flag branch (generation records).

## 3. Collection: where the data comes from

The data has three layers, each made differently. What *happened* comes from Synthea. What is *written* comes from the renderer, the order code and the note model. The *labels* come from rules (silver) or people (gold).

### 3.1 Patients: Synthea, fixed seeds

- **Synthea v4.0.0** (Apache-2.0), with the jar pinned by SHA-256 (`ed43c20a…6ecc1`, `data/data_version.json`, `external.synthea`).
- **Two seeded runs** on Oct 30, with reference date 2026-10-15:
  - seed 20261030: 480 patients aged 66–90;
  - seed 20261031: 120 patients aged 41–64.

  The run is single-threaded and byte-identical on rerun. The raw output is git-ignored and regenerated from the seeds (D-019; `data/README.md`).
- **A custom module** (`policylens/data/synthea/lbp_mri.json`) gives every patient exactly one low-back-pain episode, ending in a lumbar MRI order. Stock Synthea has no lumbar imaging (PLAN.md §9.2). A second module adds background facts at the same rates in every partition, for the near-miss templates to need.
  - The module's target rates are in `docs/specs/synthea-lbp-module.md`: red-flag branch 20%; conservative care none 10%, under 4 weeks 25%, 4–6 weeks 25%, over 6 weeks 40%; radicular 60%; prior MRI 10%; and others.
  - On the Oct 30 run all 19 checked rates fell inside their Bonferroni-corrected Wilson intervals (`policylens/data/synthea/README.md`). The realized rates themselves sit in the git-ignored cohort summary, which isn't committed.
- **Every episode falls under the pinned policy version.** Onsets start at 2025-10-23, LCD L34220 v40's effective date. Requests run 2025-10-26 to 2026-08-30.
- **Stock modules are restricted,** so that cancer, osteoporosis and injury modules can't add unplanned red flags. Any patient who already carries a red-flag condition takes the red-flag branch.

### 3.2 Notes: LLM-written, with planted difficulties

- **The model:** `google/gemma-4-31b-it` through OpenRouter, paid endpoint (D-023), one call per case, every answer cached. The pipeline's models are a different family (D-010, D-017).
- **The prompt:** `notes-v6` for every dev case except the first 20 validation cases (`notes-v5`). Every dev case was generated on Oct 30. The prompt history (v1–v6) and each check added are in `docs/specs/note-generator.md`.
- **What the model sees:** age, sex, request date, the rendered record, the notes to write, and a numbered list of content instructions in our own words. It never sees a criterion's claim, the criteria tree, the policy text, or any commercial guideline (a sentinel test checks this; D-014).
- **What the model doesn't control:** the imaging order and record extras are written by code. Order wording comes from bank A for train and validation, and bank B for dev-test and holdout (D-034).
- **Planted difficulty** (`docs/difficulty-taxonomy.md`). A planner, seeded per partition, gives each case 0–3 *hard injections* on different concepts:
  - `NEAR_MISS` from a catalogued template;
  - `VAGUE_DURATION`;
  - `CONTRADICTION` (the note overstates what the record shows);
  - `BURIED` in copy-forward text;
  - *not documented*;
  - compound negation (dev-test and holdout only).

  Plain negations and red-flag screens are style, not hard injections.
- **Every planted span is checked before a case is kept.** The model must copy each planted sentence word for word. The span is placed at its offsets and confirmed by stage 1. A concept planned silent must have none of its cue words, and the note must contain no prompt or template wording of five words or more. A failed case is retried at most twice and then replaced by the partition's next spare (rejected attempts in dev: train 6, validation 8, dev-test 10, kept in each record).
- **Cost.** D-023 estimated $1–1.50 per full pass. The actual spend on notes isn't recorded in any committed file.
- **The notes can't be regenerated byte for byte,** so they are committed (D-019). Git is their only copy.

**The stress mix, as realized in dev** (share of cases with at least one; computed for this page from the generation records):

| Hard injection | Target | train (120) | validation (80) | dev-test (80) |
|---|---|---|---|---|
| none (clean case) | 15% | 20 (17%) | 14 (18%) | 4 (5%) |
| `NEAR_MISS` | 70% | 82 (68%) | 55 (69%) | 56 (70%) |
| compound negation | 40% (dev-test, holdout) | — | — | 32 (40%) |
| not documented | 15% | 18 (15%) | 12 (15%) | 12 (15%) |
| `VAGUE_DURATION` | 15% | 18 (15%) | 12 (15%) | 12 (15%) |
| `BURIED` | 15% | 18 (15%) | 12 (15%) | 12 (15%) |
| `CONTRADICTION` | 10% | 5 (4%) | 5 (6%) | 4 (5%) |

- **Contradictions fall short of target** in every partition. The cause isn't recorded (§7).
- **Dev-test has few clean cases.** Compound negation counts as a hard injection there, which takes the clean share down to 5%. The mix is a stress mix, not a case mix: rates are set so each slice has enough items, not to look like real charts (`docs/difficulty-taxonomy.md`).
- **Slice minimums in gold dev-test:**
  - **Near-misses:** gold dev-test has 41 near-miss and vague-duration spans in notes, against a minimum of 40, plus 8 code-written order-line near-misses that don't count. Card F2's slice scores 35 of them, under its own rules (`docs/specs/f2-comparison.md`).
  - **Compound negation:** 32 cases in dev-test, against a minimum of 30. 13 run in the red-flag-present direction and 19 in the absent one.
- **Order omissions** (not hard injections; about 10% each): the prior-imaging line was left out of 13, 13 and 5 cases, and the clinical question out of 5, 3 and 4, in train, validation and dev-test respectively.

**Templates** (catalog v1, final Nov 1; SHA-256 `5f540b63…1b6e`). The catalog has 56 active templates: train 12, validation 12, dev-test 14, holdout 18. Each family sits in one partition only, so a system tuned on one partition's near-misses meets new phrasing elsewhere (B8.2, `docs/specs/template-disjointness.md`). The near-miss and vague-duration spans in dev notes, by family:

| Partition | Families (spans) |
|---|---|
| train (115) | RF `F-CHRONIC` 43, CONS `F-PRN` 34, CONS `F-VD-TIMELESS` 18, CONS `F-SCOPE` 11, TX `F-SCOPE` 9 |
| validation (73) | CONS `F-UNSTATED` 37, RF `F-RESOLVED` 32, CONS `F-VD-OPEN-START` 4 |
| dev-test (78) | TX `F-NOPLAN` 23, RF `F-EXPLAINED` 22, CONS `F-ADVICE` 15, CONS `F-VD-SEASON-COUNT` 12, CONS `F-TIMING` 6 |

### 3.3 Policy

The criteria come from LCD L34220 v40, *Lumbar MRI* (Noridian, JE and JF), from the CMS Medicare Coverage Database.
- **Pinned** by page SHA-256 and policy-text SHA-256, retrieved 2026-10-29 (`data/policies/manifest.json`; D-026, D-038, D-052).
- **Not committed.** The page is cited by ID and offsets, never redistributed (D-014).

Commercial guidelines are never sent to any model. The ACR Appropriateness Criteria the rubric cites are read by people only (D-014, D-020).

## 4. Splits: how they were made

- **Drawn once, before any note existed.** `policylens/data/splits.py` assigned each of the 600 patients a partition and a pool with seed 20261030, after Synthea ran and before any note was generated or read (`docs/specs/cases-splits.md`). The record, `data/splits/assignment.v1.json`, was committed before any case existed.
- **Patient-level.** One case per patient. An adversarial copy inherits its source's partition (dev-test).
- **Stratified by red-flag branch.** Each partition gets about the cohort's 20% share, by largest remainder. The branch itself isn't committed, because it predicts holdout statuses. It was visible for a day through PR #1 (D-028; disclosed below).
- **Spares.** A gold case whose generation was rejected is replaced by its own partition's next spare, never by another partition's patient.
- **Template-disjoint.** Every near-miss, vague-duration, negation and compound-negation template belongs to one partition, by family (§3.2). A test checks that dev uses only its own partitions' active templates. A person-run, counts-only check on the holdout found 0 exact duplicates and 3 close matches against dev sentences, left uninspected (disclosed below).
- **The holdout** (`data/cases/holdout/`, `data/gold/*holdout*.jsonl`) was generated by a person outside Claude Code, with a counts-only display (D-031), so nobody saw its contents when it was made. Only the evaluation steward opens it, at the scheduled reads.

## 5. Labeling: silver, gold, the rounds and the seals

Labels are per (case, criterion) over the 10 leaves of criteria tree v1 (frozen Nov 1, D-035), with four statuses. `NOT_MET` and `NOT_DOCUMENTED` are never merged (D-002). Each label carries its evidence spans, each with a stance and a support label.

### 5.1 Silver: by rule, from the generation records

- **No model involved.** `policylens/labels/silver.py` maps each planted span's role to a stance and support: supporting is `SUPPORTS/ENTAILED`, refuting is `REFUTES/ENTAILED`, and a near-miss is `SUPPORTS/NOT_ENTAILED`. It derives `NEEDS_JUDGMENT` from contradictions, judgment leaves and doubtful red flags (`docs/difficulty-taxonomy.md`; `docs/specs/silver-labels.md`).
- **Silver records what the generator meant,** not what a reader finds in the text. That gap is measured (§5.4).
- **Coverage.** 200 dev silver cases, 2,000 labels (`data/gold/silver_dev.jsonl`), and 200 holdout silver cases (`data/gold/silver_holdout.jsonl`, frozen).
- **Versions of the rules** (`docs/specs/silver-labels.md`):
  - **Nov 1:** rubric v1 on tree v1.
  - **Nov 3:** C2's one-quote rule and others. Dev silver now approves 46 of 200 (D-045).
  - **Nov 4:** Track A's fixes. No dev label changed.
  - **Nov 12:** the audit's rule fixes, on dev only. 356 labels changed, 17 in status, and no outcome changed.
  - **Nov 13:** V5 narrowed after a re-check.
  - **Nov 14:** holdout silver regenerated with those rules, as a recorded re-freeze (D-053).

### 5.2 The silver audit (B8.1, B9.2)

- **80 silver train cases** (800 labels), 20% of all ~400 silver, seeded. Two checkers per case, and each audits only after sealing their own gold labels. No holdout case is audited, since that would mean people reading holdout text outside a read (D-008). The holdout's rate is estimated from train's (`docs/specs/silver-audit.md`).
- **Result, after the re-audit** (`data/audit/silver_audit_report.reaudit.json`):
  - **Outcome changed: 0 of 80 cases.** The Wilson upper bound is 0.046, so this passes (≤ 0.05).
  - **Labels wrong: 136 of 800 (17%, Wilson [0.146, 0.198]),** over the 5% generator line.
    - By type: 74 missed evidence, 53 wrong evidence, 9 wrong status.
    - By criterion: C15 51, C10 46, C2 19, C5 14, C6 6. C4, C8, C9, C12 and C13 had no errors.
  - **Checker agreement:** 0.919 raw, κ 0.666.
- **What was done about it.** The rule errors were fixed in the silver rules, not by regenerating notes (which would void gold labels on the same text). The Nov 12 fixes address 127 of the 136. Two re-check rounds (58 and 25 rows) ended with every row correct (D-053).

### 5.3 Gold: by hand, three labelers, sealed

- **People only, never a model** (D-007, D-020). Labelers follow `docs/labeling-guide.md` and the per-criterion rubric (`data/criteria/rubric.v1.md`), which cites the LCD, and the ACR Appropriateness Criteria where the LCD is silent.
- **No clinician reviewed the labels.** The answer to the instructor's request by Oct 19 was no (D-020). Disagreements are settled by the three team members against the rubric, as `adjudicated` labels.
- **Blind to the generator.** Sheets show no silver label and no manifest, and labelers label the paper cases before reading the taxonomy. The exceptions are disclosed below: D-033, the template catalog, and the paper cases' author.
- **Counts.** 120 gold cases:
  - 80 dev: 40 validation and 40 dev-test, with 1,967 label rows (each labeler's own, plus 267 adjudicated, in 45 cases), settling to 800 labels;
  - 40 holdout;
  - plus the adversarial pool's 42 copies, with 420 labels.

**The rounds** (`docs/specs/labels-batches.md`; plans in `data/splits/labeling_batches.v1*.json`, which hold case IDs and handles only):

| Round | When | Cases | Who |
|---|---|---|---|
| 1 | Nov 1–2 | 30 shared validation cases (all three), plus 30 singles: 10 validation, 20 dev-test | each labeler 10 singles. Track C's labeler took dev-test singles only (D-033) |
| 2a | Nov 3 | C2, C10 and C15 relabeled on round 1's validation cases, under D-040 and D-044 | all three on the shared 30; validation singles by their labelers |
| 2b | Nov 18–20, after the row freeze (Nov 19) | 15 fresh dev-test cases shared on every leaf; 5 more singles on every leaf; the round-1 dev-test singles relabeled on the three leaves | all three |
| adversarial | Nov 19–22 | 42 copies, one labeler per copy (no κ); gold sources' copies pre-filled from the source's settled gold | split across the three (disclosed below) |
| holdout | Nov 7 (read 1, step 1) | the 40 gold holdout cases | the evaluation steward alone (D-048) |

**Agreement** (pairwise Cohen's κ per criterion on the four statuses; adjudicated labels excluded; n beside each). The numbers below are `policylens/labels/agreement.py` re-run on the committed label files for this page. They match the counts recorded at the time (`docs/status/B-phase-2-checkpoint.md`; PLAN.md status log).

| Leaf | Round 1, all pairs (n 30) | Round 1, blind pair only | Round 2a relabel (n 30) | Round 2b fresh (n 15) |
|---|---|---|---|---|
| C2 conservative care | 0.746 | **0.662** | 1.000 | 1.000 |
| C4 red flag: trauma | 0.911 | 0.867 | — | 1.000 |
| C5 red flag: cancer, infection | 0.955 | 1.000 | — | 1.000 |
| C6 red flag: neurologic | 1.000 | 1.000 | — | 1.000 |
| C8 signed order | undefined | undefined | — | 1.000 |
| C9 findings documented | 1.000 | 1.000 | — | 1.000 |
| C10 treatment change | **0.328** | **0.112** | 1.000 | undefined |
| C12 first lumbar MRI | 0.942 | 0.913 | — | 1.000 |
| C13 repeat MRI needed | undefined | undefined | — | undefined |
| C15 aggressive treatment | **0.630** | **0.444** | 1.000 | 1.000 |

- **What the columns mean.**
  - "Blind pair" leaves out the pairs with Track C's labeler, who had seen validation's manifests (D-033).
  - "Undefined" means both labelers gave one and the same status throughout (p_e = 1), which is reported as null, never 1.0.
- **Round 1** left C2, C10 and C15 below 0.70, with 28 status disagreements. The rubric was rewritten for them (D-040, then D-044) and they were relabeled.
- **Round 2a's κ of 1.0** comes after a team call that went through the disputed cases together. It shows the team reads the new rule alike; it is not an independent measure.
- **Round 2b** is the independent one: fresh dev-test cases nobody had discussed, all pairs blind. It had no status disagreement. No leaf fell below 0.70 after the row freeze, so D-050's "report, don't rewrite" rule was never used.

**Settling.** The status disagreements were settled by rubric fix and relabel, plus 4 unanimous team calls (Part A, Nov 6). Span differences were settled as one adjudicated `team` label per unit: 180 after round 1 (Part B, Nov 9, PR #32) and 84 after round 2b (Nov 21, PR #68). Every labeler's own label stays as given (`docs/specs/labels-agreement.md`).

**The seals.** Nobody sees another person's labels before all are in.
1. **Each labeler seals.** `labels/batches.py seal` writes a sorted file on the labeler's own machine and prints its SHA-256.
2. **Post only the hash.**
3. **Share the files** once every hash is posted.
4. **Collect.** `collect` refuses any file whose hash isn't the posted one.

A ruling that lands after someone has sealed means a re-seal, with the new hash replacing the old. Round 1's, 2a's and 2b's sealed files stay committed under `data/gold/labels/`, so every κ above can be re-run.

**The holdout's seals** (`data/splits/holdout_hashes.v1.json`; D-031, D-048, D-053):
- **Nov 1:** hashes of the four holdout files (cases, generation records, manifests, silver) committed before the freeze. They were re-hashed on Nov 4, unchanged.
- **Nov 7, the freeze (B9.3, PR #20):** the files committed, and the record stamped `frozen_on: 2026-11-07`.
- **Nov 7, the gold holdout labels:** sealed by the steward and added as the fifth hash (PR #24), before any read-1 metric. After the freeze the record is append-only.
- **Nov 14, the re-freeze (D-053, PR #42):** holdout silver and manifests regenerated with the fixed rules, with nobody opening them. The old and new hashes of both files are recorded under `refrozen`.
- **Reads.** Every open is logged in `evals/holdout_reads.log`. Read 1 ran on Nov 7–8, and its results stay with the team until read 2. Read 2 ran on Dec 4, by Track C (C12.1).

### 5.4 How far silver is from gold (B10.2)

On the same cases, silver rebuilt by rule against the settled gold (`docs/specs/silver-gold-gap.md`):
- **Dev-test, the out-of-sample part:** statuses agree on 397 of 400 labels (κ 0.989), and outcomes on 39 of 40. Silver approves 1 of its 10 approvals where gold doesn't.
- **Validation:** 400 of 400 and 40 of 40. But both sides there follow the same Nov 9 rulings, so it isn't independent.
- **The adversarial pool:** 350 of 350 and 35 of 35.

## 6. Uses

- **Intended:** developing and evaluating PolicyLens and its baselines, per criterion. That means retrieval, quote extraction, the two verification stages, and the decision rules, especially the near-miss and negation slices that test stage 2. Silver train is the only training data (C10.3). Validation is for tuning, dev-test is the out-of-sample dev measure, and the holdout is for the two pre-registered reads.
- **Not intended:**
  - estimating how often real charts have these problems: the mix is a stress mix (§3.2);
  - claims about real-world subgroup disparity: demographics are generated (§7);
  - training anything on dev-test or holdout templates;
  - any denial decision (D-001).
- **Leakage guards** are mapped in `docs/leakage.md`.

## 7. Known limits

- **One complete record per patient.** Fragmented care, outside-clinic records and faxes never occur. A fact the record carries is always documented in the main pools. Undocumented conservative care exists only in the adversarial pool's PT-missing copies (D-027, `docs/specs/pt-missing-copies.md`). Conservative care is mostly PT, and a rendered PT course is always one summary line.
- **The notes are LLM-written by one model,** from one prompt family, in one day (Oct 30). They are about 110–145 words per visit note, shorter than the prompt asks. They read like one writer, and planted sentences sit among neutral, record-derived prose. A system can learn the generator's habits.
- **Near-miss templates.** Each near-miss is a paraphrase of a catalogued pattern, so the slice tests those patterns and their paraphrases, not every way a chart can almost-but-not-quite meet a criterion. Negation is planted as one short clause, and compound negation only in the catalogued shapes. Each partition has only 3 to 5 families, so a result on one partition's slice is a result on a few families.
- **The template-family mix.** The families are spread unevenly, so a result on a slice partly stands for one family:
  - **Dev-test:** `TX F-NOPLAN` ("no plan is made") is 23 of 78 near-miss spans in notes, and 13 of card F2's 35 slice near-misses. B11.1 shows that the slice's under-65 near-miss gap is mostly this one family: 6 of the 10 under-65 near-misses are `F-NOPLAN`, against 7 of the 25 at 65+, and within the family the age bands don't differ (`evals/results/2026-11-26-b11.1-stratified-dev-test`, `docs/specs/stratified-tables.md`). The sex gap is the same mix: 10 of the 21 female near-misses are `F-NOPLAN`, against 3 of the 14 male ones (`…-r2`).
    - **The gap is the fine-tuned verifier's and the judge's,** not every learned row's: classical catches 13/13 of `F-NOPLAN`, deep 4/13 and foundation 0/13.
    - **The deep column there is the median seed,** `s20261032`. The deployed verifier (`s20261030`) catches 3/13 of `F-NOPLAN` and 22/22 of every other family (`evals/results/2026-12-01-b11.1-stratified-dev-test-r2`).
  - **Validation:** two families hold 69 of 73 spans.
  - **Train:** five families, with three broad templates at 20 spans each.
- **Synthetic demographics.** Age and sex are Synthea's draws, not a population's. The age skew (78% 65+) is chosen. Subgroup results test internal consistency, not real-world disparity (specification §3, "Known gaps").
- **Race is not recorded.** The cases carry no race or ethnicity, so no result is stratified by it, and PLAN.md §11.1's race stratum can't be measured. Whether Synthea's raw bundles hold one wasn't checked: they are git-ignored, and the facts file is treated like the holdout.
- **Silver is noisy at the label level.** 17% of audited labels were wrong before the fixes, though no outcome changed. The holdout's silver was never audited (D-008), and its own near-miss templates were never checked by people. Read 1 used the Nov 4 silver and read 2 uses the re-frozen silver, so the two aren't directly comparable (D-053).
- **The false-approval target can't be certified on silver.** Silver dev approves 46 of 200 cases, and certifying a 5% bound needs at least 73 approvals with none false (D-045).
- **Gold has no clinician,** and gold holdout labels have one labeler (D-048). κ rests on 30 shared validation cases (round 1) and 15 fresh dev-test cases (round 2b). Several leaves are undefined because every label had one status, and C13 is one status throughout. The adversarial pool has one labeler per copy and no κ.
- **Contradictions are rarer than planned** (4–6% of cases against 10%), so the conflict slice is small.
- **Order lines and the PT summary are written by code,** in a small set of phrasings, so a keyword matcher reads them nearly as well as silver does (disclosed below, Oct 31).
- **Some rates aren't committed:** the realized Synthea cohort rates (the cohort summary is git-ignored), the holdout's realized injection rates (counts-only by design), and the notes' actual cost.

## 8. Distribution, licensing and maintenance

- **Where:** the project repository, private until Week 14 and public after the final report (specification §3, "Retention"). The holdout files are confidential under the NDA until read 2.
- **What's committed:** the cases, generation records, manifests, labels, audit and split records, with every committed data file's SHA-256 in `data/data_version.json`, checked in CI. Raw Synthea output and the policy page aren't committed. `data/README.md` says how to restore or rebuild each.
- **Licenses:**
  - Synthea is Apache-2.0.
  - The policy is public CMS text, cited by ID and offsets (D-014).
  - **The repository license** isn't chosen yet ("before the repository is made public", README).
  - **The generated notes' terms** (Gemma's terms of use) aren't recorded anywhere yet. They should be settled with the license, before release.
- **No PHI, no IRB:** synthetic data only. The originator supplies no data. Only synthetic or public text goes to a model.
- **Maintenance.** Track B, until the course ends (Dec 15). A change to data is a recorded change: `scripts/data_version.py write` in the same commit, a decision record for anything frozen, and a re-freeze record for the holdout. Errors found later go into the failure taxonomy and the disclosures below.

## Disclosures

The rows are in date order, with the standing disclosures last. Each one is stated here and in the read 1 pre-registration. The two rows added at B12.1 (Nov 14 and Nov 28) came after read 1, so they are for read 2's pre-registration (Track C) to carry.

| Date | What | Who it affects | Record |
|---|---|---|---|
| 2026-10-29 to 10-30 | Holdout red-flag membership was visible through PR #1 (the assignment's `branch` field) | All three team members; no system read it | D-028 |
| 2026-10-31 | Track C's session read the validation concept manifests (planned statuses and planted spans) while tuning B0 rules v0 | Track C's gold labels on validation cases, including the 30 shared ones; B0's validation numbers are tuning numbers only | D-033 |
| 2026-10-31 | Code-written chart lines (imaging order, red-flag screen, PT summary) use a small fixed set of phrasings, so a keyword baseline tuned on validation reads them nearly as well as silver does | B0 and any reading of how hard the dev cases are. Fixed Oct 31 for the order: its lines are now dealt into a tuning bank and a scoring bank. The PT summary stays canonical | Phase 2 checkpoint G1; D-034 |
| 2026-11-01 | The silver audit (B8.1) checks 80 silver train cases, 20% of all ~400 silver, with no holdout case. Holdout silver isn't read, because that would mean people reading holdout text outside the scheduled reads (D-008). Its error rate is estimated from train's, as it comes from the same generator and rules, except that each partition has its own templates | Holdout silver labels and any result scored on them, the false-approval target included | team decision, Nov 1; `docs/specs/silver-audit.md`; PLAN.md §9.5 |
| 2026-11-01 to 11-02 | Round 1 dealt 20 of the 40 dev-test gold cases as singles (5, 5 and 10 per labeler), so each labeler read some dev-test charts before freezing their rows, against the experiment cards' "By people" rule. No manifest, score or error was seen. The remaining dev-test gold is labeled only after the row freeze | Every row's dev-test results: each row's frozen files are leak-checked against the 20 charts before dev-test is scored, and Week 9 reports exposed and unexposed cases apart | D-042; `docs/specs/dev-test-exposure.md` |
| 2026-11-01 | The template disjointness check on the holdout (person-run, counts only) found 0 exact duplicates and 3 close matches (token overlap of 0.8 or more) between holdout template quotes and dev note sentences. The close matches were not inspected, so nobody read holdout text outside a scheduled read (D-008) | Any holdout result that a phrasing seen in dev could help: up to 3 template quotes may sit close to dev wording. Exact reuse is ruled out | `docs/specs/template-disjointness.md`; Phase 2 checkpoint |
| 2026-11-03 | The C10 rule that a clinical question only characterizing an established diagnosis is `NOT_DOCUMENTED` (D-040) is exercised on train and validation only: both such order wordings were dealt to bank A (D-034), so no dev-test or holdout order carries one | C10 results on dev-test and the holdout say nothing about that branch; the train audit's C10 rate covers it | `docs/specs/silver-labels.md`, Nov 3 update |
| 2026-11-03 | After the Nov 3 silver update, silver dev approves 46 of 200 cases (23%). The false-approval target needs at least 73 approvals with none false (37% of 200), so the silver holdout, from the same generator, cannot certify 5% even with no false approval (46 approvals bound it at 7.7%). All 15 approvals lost on dev come from C2's one-quote rule (D-040) | The false-approval claim on the silver holdout: pre-registered as a limit, not a target met; F3's coverage | D-045 |
| 2026-11-03 | Stage 2 disagrees with gold support labels on 43% [39%, 47%] of gold validation spans (round 1, provisional) and 56% of silver ones, far over C9.3's 10% line, so it is advisory from `pipeline-v3`: a case that would auto-approve escalates instead, its rejections still escalate, and every status, citation and verdict is unchanged | Every pipeline result from `pipeline-v3` on: no auto-approval until a verifier passes C9.3 on settled gold dev (never the holdout) with its own record, merged before read 2's pre-registration; F3's PolicyLens row lists it as a limitation; read 1's support precision measures this same stage 2 | D-047 |
| 2026-11-03 | D-044's `NOT_DOCUMENTED` branch for C10, a clinical question about the presenting complaint alone (the cause of sciatica, back pain or plain leg numbness), never occurs in a generated order: every question the generator writes names a diagnosis, a red-flag finding or a treatment decision. Its `MET` branch occurs, in the neurologic red-flag questions ("the cause of lower limb weakness") | C10 results on synthetic orders say nothing about that branch; gold labels follow it wherever a note asks that way | D-044; `policylens/data/notes/order.py` |
| 2026-11-04 | The 40 gold holdout cases are labeled by one person, the evaluation steward, as read 1's first step (D-048). The steward reads them by hand before three of their rows (C10.1–C10.3) freeze in Week 10. Every later change to those rows goes into read 2's pre-registration, signed off by Tracks A and B | The gold holdout labels (no second labeler; κ comes from the 30 shared dev cases) and read 2's results for those rows | D-048 |
| 2026-11-07 | The holdouts were frozen (B9.3) before the silver audit finished (B9.2): the round-1 settle and the re-audit after the Nov 3 update are still open, so holdout silver is frozen as the Nov 4 rules wrote it. If the re-audit finds a rule error, the fix is made on dev cases only, and holdout silver is regenerated by the fixed rules with nobody opening it, as a recorded re-freeze (a decision record with the rule and the old and new hashes, before read 2's pre-registration) | Holdout silver labels and any result scored on them: read 1's silver numbers use the Nov 4 rules; read 2 uses the re-frozen silver if a fix is made | PLAN.md B9.2; Track A, Nov 7 |
| 2026-11-12 | The silver audit (B9.2) ended with no case's outcome changed (0 of 80; Wilson upper 0.046), but 136 of 800 audited labels wrong (17%, Wilson upper 0.198). The rule errors were fixed on dev silver only, following Track A's Nov 9 rulings: C15's record lines, reports and order questions, C10's plan sentence, C2's short care, NM-RF-05, and C5's review-of-systems denials. That changed 356 dev labels (17 in status) and no outcome, and addresses 127 of the 136 audited errors. A re-check of 58 changed labels found 15 wrong (C2 complete denials), and V5 was narrowed on Nov 13 to fix them. NM-RF-05 now reads REFUTES/NOT_ENTAILED and is kept out of C6's manifest, so dev's 3 NM-RF-05 spans (train) drop out of the near-miss catch rate and the verifier-training pairs; supporting such a near-miss in the manifest is a later schema change. Holdout silver is unchanged (the Nov 4 rules) until a recorded re-freeze | Dev silver results from before Nov 12, including the logged validation-silver baselines, which are re-logged; holdout silver results until the re-freeze; read 1's silver numbers (Nov 4 rules); the near-miss catch rate and C10.3's training pairs (3 train spans fewer) | `docs/specs/silver-labels.md`, Nov 12 update; `data/audit/` |
| 2026-11-14 | The holdout silver labels and manifests were regenerated with the B9.2 rules, by a person, with nobody opening them, as a recorded re-freeze (D-053, PR #42). Only those two files changed. Their old and new hashes are under `refrozen` in the freeze record. The holdout's own near-miss templates were never audited by people (the fixes were found on train) | Holdout silver results: read 1 scored the Nov 4 silver and read 2 scores the re-frozen silver, so their silver numbers aren't directly comparable | D-053; `data/splits/holdout_hashes.v1.json` |
| 2026-11-18, revised 11-19, 11-21 and 11-22 | The adversarial pool (B10.1) is 42 copies made by code from 17 dev-test sources: 9 without conservative care (T1), 17 without the outside prior imaging (T2), 13 without the clinical question (T3: 8 on the red-flag path, and 5 on the conservative path, which also lose the visit note's plan sentence, Track A's Nov 19 ruling) and 3 "doesn't over-ask" copies that keep the order's question. 9 sources give two copies and 8 give three. 4 conservative-path T3 copies were dropped, because they would lose C15 as well. Their gold labels come from people, one labeler per copy, so there is no κ on this pool. A gold source's copies are pre-filled from the source's settled gold for a second person to confirm or correct, which anchors the confirmer on the source's labels; a silver source's copies are labeled blank, at most one copy of a source per person (re-dealt Nov 21), except 5 copies of 2 silver sources that one labeler had labeled before the re-deal, reading the sibling copies of each. After labeling, 7 copies whose gold-derived outcome isn't their transform's expected one are dropped from the scored pool and counted, as the plan's rule says: 3 whose source's own gold doesn't approve, 2 sent to a nurse by a doubtful red flag, and 2 asking for more than the removed leaf. The scored pool is 35 (T1 8, T2 15, T3 10, over-ask 2); the dropped copies' labels stay, listed in `data/gold/adversarial_dropped.json`. T2 has no "doesn't over-ask" copy, because no source's notes mention prior imaging. Vague-duration sources are skipped, so 3 of the Nov 1 copies were dropped. The labelers will know each case is a copy | Any result on the adversarial pool: copies of one source aren't independent, so results are reported per transform with the source count; T2 says nothing about over-asking for C12; T3's conservative-path copies are only those with a surgery or injection line, so they say nothing about a chart whose only C15 evidence is the plan sentence | D-060; `docs/specs/adversarial-subset.md` |
| 2026-11-28 | The realized stress mix in dev (B12.1, from the generation records) misses one target: contradictions are planted in 5 of 120 train cases, 5 of 80 validation and 4 of 80 dev-test, against 10%. Every other hard injection is within two points of its target. Dev-test's clean share is 5% (target 15%), because compound negation counts as a hard injection there. The holdout's realized rates aren't measured (D-008) | Any result on the contradiction slice (small), and any reading of dev-test as "mostly clean" | this datasheet, §3.2 |
| standing | Gold labelers know the injection template catalog exists; all three review or build from it | All gold labels | labeling guide, changelog |
| standing | The paper cases were written by the Track B owner, who also labels them; a Track A member labels 4 of them before reading the taxonomy | The labeling guide's Section 5 | labeling guide, changelog |
