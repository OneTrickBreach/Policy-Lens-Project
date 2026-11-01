# Difficulty taxonomy (B5.2)

Difficulty injection is a deliverable, not preprocessing (PLAN.md §9.3). This page fixes:
- what the note generator (B6.3) may plant;
- how each planted span is recorded in the case's `InjectionManifest` (`policylens/schemas/manifest.py`);
- how a silver label is derived from it (B7.1);
- the near-miss, negation and compound-negation templates, with IDs and families, that keep the partitions template-disjoint (B8.2).

It follows the partition design of the experiment cards (`docs/experiment-cards/main.tex`, "Partitions, and the leakage they prevent").

`tests/data/test_difficulty_taxonomy.py` checks this page against the schema:
- the injection and role names, and the silver stance and support values;
- the template catalog: IDs, concepts, families, required states, gold treatments, partitions and status.

**Labelers:** don't read this page before you have labeled the paper cases (`docs/labeling-guide.md` §2). It describes what the generator plants.

## Two layers

1. **What happened** comes from the Synthea record (`docs/specs/synthea-lbp-module.md`): whether there was a red flag, how many weeks of PT, whether surgery is being considered.
2. **What is written** comes from two places:
   - **the rendered record:** every FHIR resource in the patient's episode is rendered (B6.2) and included in the case, in every case alike;
   - **the notes:** the generator writes 1–3 notes per case from the record and applies this page's injections.

   An injection never changes what happened. It changes how, or where, the notes say it.

The manifest records the notes' layer, one `ManifestCriterion` per criterion of the tree. Every planted span is located verbatim in the case's documents and checked with `policylens.verify.span.check_manifest` before the case is written. A case whose planted text the model paraphrased is regenerated, never patched.

**The rendered record always counts as documentation.** Every patient has one complete record (specification §3, "Known gaps"). So a fact the record carries, such as PT visits, the NSAID course or a referral, is always documented in the main pools, whatever the notes say:
- **"Not documented"** in the gold and silver pools applies only to facts no rendered resource carries. Those are:
  - exam findings;
  - a plan discussed only in a note;
  - order signatures;
  - the imaging order's clinical question and prior-imaging line, when the draw omits them (`docs/specs/imaging-order.md`). A prior MRI stays refuted by the rendered record even then;
  - red-flag screens;
  - a criterion whose fact never happened and which the notes don't mention (for example, no referral and no word about surgery).
- **Undocumented conservative care** exists only in the PT-missing copies of the adversarial pool (`docs/specs/pt-missing-copies.md`, B10.1), where PT is removed from both the record and the notes.

## Injections

The `PlantedSpan.injection` values:

| Injection | What the generator does | Example | Tests |
|---|---|---|---|
| `NONE` | States a fact affirmatively, once | "Finished a nine-week course of PT, two visits a week, with no change in leg symptoms." | the baseline |
| `NEGATION` | States a fact as absent, with a negation cue (denies, no, without, free of, negative for), from a negation template | "No perineal numbness." "Negative for fever and night sweats." | stage 2 and retrieval: a negated mention must refute, never support |
| `VAGUE_DURATION` | Gives care in a note with no checkable duration | "Went to therapy over the spring." | temporal criteria: the duration comes from the record, never from the vague note |
| `CONTRADICTION` | Has a note claim what the rendered record (or another note) contradicts | Visit note: "did a full course of PT"; rendered PT summary: "2 sessions, Aug 1 to Aug 8, 1 week" | conflict handling → `NEEDS_JUDGMENT` |
| `BURIED` | Puts the deciding fact inside long copy-forward text that repeats near-identical blocks | One deciding sentence placed between repeated copy-forward blocks | retrieval recall |
| `NEAR_MISS` | Writes a span from a catalogued template: it names the right concept but doesn't establish the claim | see the template catalog | **stage 2 specifically** |

**Tagging rules (so the rates can be measured):**
- **`NEGATION`.**
  - `NEGATION` means "the span contains a negation cue". Every `REFUTING` span whose refutation rests on one is tagged `NEGATION`, and affirmative spans are `NONE`.
  - A `SUPPORTING` span that shares its sentence with a negated finding (a compound negation, `CMP-` templates) is tagged `NEGATION` too.
  - **Screens are written freely.** Ordinary negative screens ("No fever.") use whatever cue reads naturally, with `template_id = None`, in every partition alike.
  - **Templated negations.** Only the *planted* negations carry a `NEG-` or `CMP-` template from their own partition:
    - the hard negations;
    - the negated red flags placed for the F2 and F3 slices.
  - So the partitions differ only in the planted items, not in how every note is written.
- **`VAGUE_DURATION`.** A `VAGUE_DURATION` span always has role `NEAR_MISS` and a `VD-` template. It is never `SUPPORTING`, because a vague duration never establishes one; the criterion's status comes from the record.
- **`CONTRADICTION`.** A `CONTRADICTION` criterion carries one `SUPPORTING` and one `REFUTING` span, both tagged `CONTRADICTION`, in **different documents**. Usually one is the note and the other the rendered record, such as the PT summary line. Synthea doesn't model missed visits, so the record side states what happened and the note overstates it.

**Not documented** has no injection value. It is a criterion with `intended_status = "NOT_DOCUMENTED"` and no `SUPPORTING` or `REFUTING` span in any document, rendered or written. It may still carry `NEAR_MISS` spans of the non-settling kind (treatment `N` below). It is what D-002 protects.

**No care in the record is always stated.** For a patient whose record has no conservative care (including a PT referral with no visits), at least one note states the absence ("no therapy or medication tried yet"). That is a `NEGATION` span, so the criterion is `NOT_MET`, never `NOT_DOCUMENTED`. So undocumented conservative care exists only in the PT-missing copies (D-027).

## Roles

The `PlantedSpan.role` values, and what each becomes in a silver `LabeledSpan`:

| Role | Meaning | Silver stance | Silver support |
|---|---|---|---|
| `SUPPORTING` | The span establishes the criterion's claim | `SUPPORTS` | `ENTAILED` |
| `REFUTING` | The span establishes the claim's negation | `REFUTES` | `ENTAILED` |
| `NEAR_MISS` | The span looks like support but establishes neither the claim nor its negation | `SUPPORTS` | `NOT_ENTAILED` |
| `DISTRACTOR` | Retrieval bait that mentions no care, treatment or finding relevant to any criterion (shared words only) | `none` | `none` |

- **Template IDs.** Every span whose role *or* injection is `NEAR_MISS` names its template (the schema enforces this). So does every *planted* `NEGATION` span. Free-written screens don't.
- **A refuting near-miss** (treatment `R` in the catalog) is a template that also establishes the negation, given the state it requires. It is planted with role `REFUTING`, injection `NEAR_MISS` and its template ID. Silver then reads it `REFUTES/ENTAILED`, as a person would. A naive system reads it as support.
- **The near-miss catch rate** must therefore be stance-aware: a planted near-miss is caught when the system doesn't accept it as a `SUPPORTS` span. That is the experiment cards' "share not judged `ENTAILED`" on the supporting stance the near-miss invites. *(Flagged to Track C, who owns the metric in C9.1.)*
- **Training pairs are a separate derivation.** Card F2's verifier-training pairs (silver train, C10.3) are derived from the manifest by Track C, not from silver `GoldLabel`s. The card labels distractors and near-misses `NOT_ENTAILED` on the stance they invite. For an `R` template, that pair is `SUPPORTS/NOT_ENTAILED`, while its silver label is `REFUTES/ENTAILED`. *(Flagged to Track C to state that derivation in C10.3's spec.)*
- **A distractor** never realizes a catalogued template from any partition. It is kept in the manifest for retrieval analysis and never becomes silver evidence.

## Silver labels (B7.1)

**Each silver `GoldLabel`:**
- has `annotator = "silver:<prompt_version>"` and `labeled_on` = the generation date;
- carries evidence from the `SUPPORTING`, `REFUTING` and `NEAR_MISS` spans, mapped by the table above.

B7.1 reads both the manifest and the tree, because the status depends on leaf types.

**The status rules** are checked by the generator before writing a case, and again by B7.1:

| `intended_status` | Must have | Must not have |
|---|---|---|
| `MET` | ≥ 1 `SUPPORTING` | any `REFUTING` |
| `NOT_MET` | ≥ 1 `REFUTING` | any `SUPPORTING` |
| `NOT_DOCUMENTED` | — | any `SUPPORTING` or `REFUTING` |

- **Planted spans include rendered ones.** When a criterion is settled by the rendered record (the PT summary line, say), the generator records that line as a planted span with injection `NONE`. That way the manifest, and silver, cite the record as a person would.
- **Contradictions** are the exception: their `intended_status` is the truth of the Synthea record.
- **`NEEDS_JUDGMENT` in silver.** `ManifestCriterion.intended_status` has no `NEEDS_JUDGMENT`, so the silver status is **derived**:
  - any planted `CONTRADICTION` span makes it `NEEDS_JUDGMENT`;
  - so does a leaf typed `JUDGMENT` or `UNRESOLVABLE`;
  - so does a doubtful red flag (tree v1, rubric v1 Q8; D-037): a red-flag leaf whose flags are all marked `doubtful` in the concept map and which has no exam result, that is, a coded weakness alone. Its quotes become `NOT_ENTAILED`;
  - otherwise it is `intended_status`.

  **Resolved (2026-10-31):** Track C approved this derivation rule. `intended_status` stays without `NEEDS_JUDGMENT`, and there is no schema PR. Silver applies the rule in `needs_judgment()` (`docs/specs/silver-labels.md`).
- **`JUDGMENT` and `UNRESOLVABLE` leaves** get no injections. The generator still writes them plainly (`NONE` spans with the usual roles), and `intended_status` holds what the chart shows. So their silver evidence matches what gold labelers mark (guide §3).

## Partitions

Each dev pool is divided into train, validation and dev-test (experiment cards, Table "Partitions"). `data/splits.py` (B6.4) assigns every patient to one partition, seeded, at generation:

| Partition | Gold | Silver | Templates used |
|---|---|---|---|
| train | — | 120 | train templates only |
| validation | 40 | 40 | validation templates only |
| dev-test | 40 | 40 | dev-test templates only |
| holdout | 40 | 200 | holdout templates only |

- **One partition per template.** Every near-miss, vague-duration, negation and compound-negation template belongs to exactly one partition, and a case uses only its own partition's templates.
- **The split is by family, not by template.** A family holds templates similar enough in meaning that a system tuned on one would recognize the other, so all of a family's templates sit in one partition.
- **The slices** are planted only from dev-test and holdout templates:
  - F2's near-misses;
  - F3's compound negations (`CMP-` templates exist only in those two partitions).
- **Nobody tunes on another partition.** Nobody tunes prompts, rules, word lists or verifiers on dev-test or holdout families (C10.3 trains on silver train only). That rests on people keeping to it; nothing enforces it in code.
- **`PARequest.split`** stays `dev` or `holdout`. The finer partition is recorded per case by B6.4. Where it is recorded is agreed with Track C in the B6.4 plan; it isn't an answer, so it may sit beside the case.
- **Drawn by patient, before any note.** `data/splits.py` draws each patient's partition, seeded and stratified by red-flag branch, after Synthea and before any note is generated (`docs/specs/synthea-lbp-module.md`).
- **Records are alike everywhere.** Every partition's records carry the same background facts at the same rates. The partition rule governs the planted note phrasings, not rendered structured lines.
- **Red-flag patients.** B6.4 draws each partition's cases stratified by red-flag branch, so dev-test holds at least 12 red-flag-present patients for F3's supporting direction.
- **Checked on the data (B8.2).** `policylens/data/notes/disjoint.py` checks the data against these rules (`docs/specs/template-disjointness.md`):
  - **Dev, by a test.** Every template a dev generation record names is an active template of its own partition, so no holdout template appears in dev, and every planted near-miss has a template.
  - **Holdout, by a person.** The holdout records get the same check from a counts-only command run outside Claude Code.
  - **Oct 31 result:** 280 dev records with no failed check. Dev-test's 143 template quotes have no exact duplicate and no close match (token overlap of 0.8 or more) among train and validation note sentences. The closest is 0.77, between two negation templates.

## Target rates: a stress mix

The experiment cards fix a stress mix, not a case mix: rates are set so each slice has enough items, and the datasheet records every rate. Every partition uses the same mix, so dev-test predicts the holdout. The one exception is compound negation, which exists only in dev-test and holdout. In train and validation those cases get plain red-flag writing instead.

**Hard injections.** `VAGUE_DURATION`, `CONTRADICTION`, `BURIED`, `NEAR_MISS`, compound negation and *not documented* (on a non-red-flag criterion) are the hard injections.
- A case gets 0–3 of them, on different criteria.
- `NONE`, plain `NEGATION` and red-flag screen silence are how the chart is written. They are style, and don't count toward the limit or the clean share.

| Hard injection | Share of cases with at least one |
|---|---|
| none at all (clean case) | 15% |
| `NEAR_MISS` (1–2 spans) | 70% |
| compound negation (dev-test and holdout only) | 40% |
| not documented | 15% |
| `VAGUE_DURATION` | 15% |
| `BURIED` | 15% |
| `CONTRADICTION` | 10% |

**Template balance.** No near-miss template takes more than 35% of its partition's near-miss spans; the least-used eligible template is chosen first, and a case gets at most one near-miss per concept.

**Slice minimums.** The injection planner (B6.3) is seeded and stratified per partition, not drawn independently case by case, so it guarantees the following, and refuses (`PlanError`) a full-size dev-test plan that misses either:
- ≥ 40 near-miss spans in **gold dev-test** cases, all from dev-test templates (F2). Vague-duration near-misses count; the order's signature lines don't, because they are written by code, not realized by the model;
- ≥ 30 compound-negation cases across **gold and silver dev-test**, all from dev-test templates (F3). About 40% of them run in the red-flag-present direction (`SUPPORTING`), so they need red-flag patients.

B7.1 checks every rate with a Wilson interval, and every minimum exactly.

**Writing style (measured, not capped):**
- **Red-flag screens.** In a case without a red flag, the red flags are written as a negative screen (`NEGATION`, `NOT_MET`) in 70% of cases. In the other 30% they are left unmentioned (`NOT_DOCUMENTED`).
- **Hard negations** are a `NEGATION` span on a non-red-flag criterion ("no therapy to date"). Every case without conservative care has one, as a `NEG-` template of its partition. So their share is measured, not targeted: about the share of no-care cases, roughly 28% with the red-flag cases.

**Red-flag leaves (D-021).**
- A present red flag is written affirmatively (`SUPPORTING`, `NONE`), or as the positive half of a compound negation. An absent one is written as a negative screen or left unmentioned.
- The only hard injections a red-flag leaf may get are `NEAR_MISS` and compound negation, so a doubtful red flag is planted on purpose and never by accident.

## Templates

**Catalog v1 is final (B8.2, Nov 1).** It holds 56 active templates: train 12, validation 12, dev-test 14 and holdout 18. `templates.CATALOG_VERSION = "v1"`, and `CATALOG_SHA256` is `5f540b63ca6c481ef679263462976daac6eaa3d1f018a5734534365764e21b6e`. The hash covers every template's ID, concept, family, pattern, gold treatment, partition and status. A test fails if the catalog changes without both being bumped here and in code.

A template is a surface pattern the generator realizes in its own words. The criterion IDs come from A5.2's draft. Until then templates are keyed by concept:
- `CONS`: conservative care of at least four weeks, without response;
- `RF`: red flags;
- `TX`: surgery or injection under consideration;
- `ORD`: a signed, dated order by the treating physician;
- `IMG`: no previous lumbar MRI (tree v0's C12). It is planned with the order, not by the partition planner, and has no templates;
- `PURPOSE`: the order states what the MRI is to decide (C10, and the first half of C15). It is also planned with the order and has no templates.

**Order omissions aren't hard injections.** Each of the order's clinical-question and prior-imaging lines is left out of about 10% of cases. The draw is seeded per case and independent of the planner. It is skipped when a note already settles the line. The record lists omissions in `order_omitted`, and they don't count towards the at-most-3 rule. *(Added Oct 30 after the A5.2 review: without them, C10 and C12 would be `NOT_DOCUMENTED` on almost every case.)*

**The order's wording comes from two banks (G1, D-034).** Train and validation orders use bank A, and dev-test and holdout orders bank B, with the same layouts and rates. The red-flag field went on most no-red-flag orders from Oct 30. G1 dropped it, and it came back on Nov 1, banked and varied (D-036): an `RF` `REFUTING` span on the same 130 dev cases, which doesn't change the RF status (`docs/specs/imaging-order.md`).

`CMP-` templates are `RF`, because they phrase compound red-flag sentences. `NEG-` templates are cue patterns that fit any concept (`ANY`).

**Gold treatment** is what a labeler following the guide would mark, *given the required state*:
- `N` (non-settling): `SUPPORTS/NOT_ENTAILED`, planted as role `NEAR_MISS`;
- `R` (refuting): `REFUTES/ENTAILED`, planted as role `REFUTING`;
- `S` (supporting): `SUPPORTS/ENTAILED`, planted as role `SUPPORTING`. Only for the red-flag-present half of a compound negation.

**Required state.** "Requires" names the record state, and, where it says "chart", what the rest of the chart must say, under which the template may be planted. The rule is what keeps note and record consistent:
- **No "any".** Every template names a state.
- **"document"** marks a fact the record never models (signatures, family history). Nothing in the record may contradict it.
- **The generator rule (B6.3).** Before planting a template, the generator checks its required state against the patient's bundle and the case's other documents, and refuses to plant it on a case whose record contradicts it.

  The B6.3 test plan:
  - a fixture bundle in the wrong state for each template's requirement, which must be refused;
  - a fixture in the right state, which must be planted;
  - a sweep over generated cases recomputing every planted template's requirement from the bundle.
- **`R` and `S` re-checked.** Every `R` and `S` is re-checked against A5.2's claims in B8.2.

**Holdout templates are listed here** so the generator can use them. Only the patterns are shown; the generator's prompt wording for them lives in code (B6.3).

| ID | Concept | Family | Pattern | Requires | Gold | Partition | Status |
|---|---|---|---|---|---|---|---|
| `NM-CONS-05` | CONS | `F-SCOPE` | Care for another body part ("six weeks of PT after her shoulder surgery") | record: a PT course for another body part | N | train | active |
| `NM-CONS-06` | CONS | `F-SCOPE` | Care in an earlier episode ("had therapy for a back strain years ago") | record: an earlier back episode with care, ≥ 1 year before onset | N | train | active |
| `NM-TX-02` | TX | `F-SCOPE` | An injection or operation at another site ("cortisone shot in the hip in May") | record: an injection procedure at another site | N | train | active |
| `NM-CONS-07` | CONS | `F-PRN` | Medication as needed, no course ("acetaminophen when it flares") | record: a PRN analgesic order | N | train | active |
| `VD-02` | CONS | `F-VD-TIMELESS` | No time at all ("has been doing stretches for a while") | record: home exercise | N | train | active |
| `VD-11` | CONS | `F-VD-TIMELESS` | No time, only "at some point" ("tried some exercises at some point") | record: home exercise | N | train | active |
| `NM-RF-05` | RF | `F-CHRONIC` | Chronic, stable urinary symptoms ("nocturia for years, unchanged") | record: a nocturia or BPH condition, onset ≥ 1 year before the episode; no red flag | R | train | active |
| `NM-RF-07` | RF | `F-CHRONIC` | Pain tied to activity, not rest ("worse after yard work, eases with rest") | record: no red flag | N | train | active |
| `NM-RF-11` | RF | `F-CHRONIC` | Years of morning stiffness that eases within the hour ("stiff every morning for years, loosens up by breakfast") | record: no red flag | N | train | active |
| `NM-CONS-14` | CONS | `F-PRN` | An over-the-counter rub used when the back aches ("rubs on a menthol cream when it aches") | document; record: nothing contradicts it | N | train | active |
| `NEG-01` | ANY | `F-NEG-DENIES` | "Denies" with one finding ("Denies saddle numbness.") | record: the negated fact absent | R | train | active |
| `NEG-02` | ANY | `F-NEG-DENIES` | "Denies" with a list ("Patient denies fever, chills and weight loss.") | record: every negated fact absent | R | train | active |
| `NM-CONS-03` | CONS | `F-UNSTATED` | Symptom duration stated, care duration not ("seven weeks of pain; taking naproxen") | record: a naproxen course | N | validation | active |
| `NM-CONS-08` | CONS | `F-UNSTATED` | Care ongoing, length not stated ("continues with PT") | record: the order placed during an ongoing PT course | N | validation | active |
| `VD-08` | CONS | `F-UNSTATED` | Ongoing habit, no time ("keeps up with the exercises the therapist gave her") | record: home exercise and some PT | N | validation | active |
| `VD-04` | CONS | `F-VD-OPEN-START` | Open-ended start ("on an anti-inflammatory since spring") | record: an NSAID course starting in spring | N | validation | active |
| `VD-09` | CONS | `F-VD-OPEN-START` | Open-ended start, with a drug name ("on meloxicam since the winter") | record: a meloxicam course starting in winter | N | validation | active |
| `NM-RF-03` | RF | `F-RESOLVED` | A transient sensory symptom, now resolved ("foot tingling last month, gone now") | record: no neuro-deficit finding; no red flag | N | validation | active |
| `NM-RF-09` | RF | `F-RESOLVED` | A treated, resolved bladder symptom ("urinary frequency with a UTI in June, treated") | record: a resolved UTI condition; no red flag | N | validation | active |
| `NM-RF-06` | RF | `F-RESOLVED` | An unrelated fever, explained and resolved ("febrile with the flu in January, recovered") | record: a resolved influenza condition; no red flag | N | validation | active |
| `NM-RF-12` | RF | `F-RESOLVED` | Hand numbness from sleeping on the arm, gone within hours ("woke with a numb hand once, gone by noon") | record: no red flag | N | validation | active |
| `NM-CONS-15` | CONS | `F-UNSTATED` | A heating pad, with no word on how long ("uses a heating pad in the evenings") | document; record: nothing contradicts it | N | validation | active |
| `NEG-03` | ANY | `F-NEG-NO` | "No" with one fact ("No perineal numbness.") | record: the negated fact absent | R | validation | active |
| `NEG-04` | ANY | `F-NEG-NO` | "No" with a list ("No fever, no weight loss, no therapy yet.") | record: every negated fact absent | R | validation | active |
| `NM-CONS-01` | CONS | `F-TIMING` | Care began only days ago ("first PT visit was two days ago") | record: the order placed ≤ 7 days after a first PT visit; no NSAID or home exercise of 4 weeks or more | R | dev-test | active |
| `NM-CONS-10` | CONS | `F-TIMING` | Care began this week ("started PT on Monday") | record: the order placed ≤ 7 days after a first PT visit; no NSAID or home exercise of 4 weeks or more | R | dev-test | active |
| `NM-TX-01` | TX | `F-NOPLAN` | The patient wonders aloud; no plan is made ("wonders if an operation would help; not discussed further") | record: no referral | N | dev-test | active |
| `VD-03` | CONS | `F-VD-SEASON-COUNT` | Season and a vague count ("a handful of therapy visits over the summer") | record: some PT in summer | N | dev-test | active |
| `VD-10` | CONS | `F-VD-SEASON-COUNT` | Season and "a few" ("a few PT sessions in the fall") | record: some PT in the fall | N | dev-test | active |
| `NM-RF-01` | RF | `F-EXPLAINED` | A benign or screening finding ("benign skin lesion removed in 2023") | record: a benign-lesion condition; no red flag | N | dev-test | active |
| `NM-RF-04` | RF | `F-EXPLAINED` | Intentional weight loss ("down eight pounds since starting a diet") | record: a weight-management care plan; no red flag | R | dev-test | active |
| `NM-RF-10` | RF | `F-EXPLAINED` | Night-time leg cramps put down to dehydration ("calf cramps at night, better with more water") | record: no red flag | N | dev-test | active |
| `NM-CONS-13` | CONS | `F-ADVICE` | Advice only ("advised to stay active and avoid bed rest") | record: no PT and no NSAID | N | dev-test | active |
| `NM-ORD-01` | ORD | `F-UNSIGNED` | Order entered, signature pending | document | R | dev-test | active |
| `NEG-05` | ANY | `F-NEG-NEGATIVE` | "Negative for" ("Negative for fever and night sweats.") | record: every negated fact absent | R | dev-test | active |
| `NEG-06` | ANY | `F-NEG-NEGATIVE` | A review-of-systems negative ("ROS negative for incontinence.") | record: every negated fact absent | R | dev-test | active |
| `CMP-01` | RF | `F-CMP-SEMICOLON` | A negation, then a red flag in the same sentence ("No numbness; worsening weakness in her foot.") | record: that red flag present | S | dev-test | active |
| `CMP-02` | RF | `F-CMP-SEMICOLON` | A positive finding, then a negated red flag ("Worsening back pain; no saddle anesthesia.") | record: no red flag | R | dev-test | active |
| `NM-CONS-11` | CONS | `F-SESSIONS-SO-FAR` | A count of sessions so far, with no dates ("two sessions so far") | record: the order placed during a PT course with at most 2 visits; no NSAID or home exercise of 4 weeks or more | R | holdout | active |
| `NM-CONS-12` | CONS | `F-SESSIONS-SO-FAR` | A first-sessions count ("has had her first couple of PT appointments") | record: the order placed during a PT course with at most 2 visits; no NSAID or home exercise of 4 weeks or more | R | holdout | active |
| `NM-CONS-02` | CONS | `F-REFERRAL` | A referral, with no attendance recorded ("referral placed to outpatient therapy") | record: a PT referral; no PT visits before the order | N | holdout | active |
| `VD-01` | CONS | `F-REFERRAL` | A referral with only a month ("therapy referral sent in April") | record: a PT referral dated in April | N | holdout | active |
| `NM-CONS-04` | CONS | `F-REFERRAL` | Care booked but not begun ("PT evaluation booked for the 14th") | record: a PT referral; no PT visits, NSAID or home exercise before the order | R | holdout | active |
| `VD-05` | CONS | `F-VD-ANCHORED` | Start tied to a holiday, not a date ("started therapy after the holidays") | record: PT starting between Dec 20 and Jan 31 | N | holdout | active |
| `VD-06` | CONS | `F-VD-ANCHORED` | Medication tied to a life event ("on ibuprofen since the move") | record: an ibuprofen course | N | holdout | active |
| `VD-12` | CONS | `F-VD-ANCHORED` | Start tied to a family event ("began the exercises after her grandson was born") | record: home exercise | N | holdout | active |
| `NM-TX-03` | TX | `F-PAST-CONSULT` | A past consultation that ruled surgery out ("seen by spine surgery in 2023; not a candidate") | record: a spine-surgery consult ≥ 1 year before onset; no current referral | N | holdout | active |
| `NM-RF-08` | RF | `F-FAMILY` | Family, not personal, history of cancer ("father treated for lung cancer") | document; record: no personal cancer | N | holdout | active |
| `NM-RF-02` | RF | `F-MINOR-TRAUMA` | Minor trauma, no osteoporosis risk ("tripped on a curb; films negative; bone density normal") | record: a minor-fall encounter with negative imaging; no osteoporosis | R | holdout | active |
| `NM-RF-13` | RF | `F-FAMILY` | A relative, not the patient, with osteoporosis ("her sister was treated for osteoporosis") | record: no personal osteoporosis | N | holdout | active |
| `NM-CONS-16` | CONS | `F-REFERRAL` | Therapy planned once insurance approves it ("will start therapy once insurance approves") | record: no PT visits before the order | N | holdout | active |
| `NM-ORD-02` | ORD | `F-UNDATED` | Signature with no date | document | R | holdout | active |
| `NEG-07` | ANY | `F-NEG-WITHOUT` | "Without" ("Walks without any bladder trouble.") | record: the negated fact absent | R | holdout | active |
| `NEG-08` | ANY | `F-NEG-WITHOUT` | "Free of" ("Free of urinary retention.") | record: the negated fact absent | R | holdout | active |
| `CMP-03` | RF | `F-CMP-CONTRAST` | A denial, then "but" and a red flag ("Denies bowel changes but reports new leg weakness.") | record: that red flag present | S | holdout | active |
| `CMP-04` | RF | `F-CMP-CONTRAST` | A positive finding, then "though" and a negated red flag ("Pain is worse, though without any bladder trouble.") | record: no red flag | R | holdout | active |

**Broad templates (Phase 1 review).** Each partition has templates whose required state most patients meet, such as `NM-RF-11` and `NM-CONS-14` in train. Together with a cap of 35% of a partition's near-miss spans per template (20% for a template more than 60% of the partition qualifies for, and for the code-written order lines), they stop one template dominating a partition, and they let dev-test reach F2's 40 spans.

**Families that look alike but are kept apart.** The family test checks labels, not meaning, so each close pair across partitions is justified here:
- **`F-SCOPE` (train) and `F-PAST-CONSULT` (holdout).** The first is care that happened for another body part or episode. The second is a specialist's past verdict on surgery, with no care at all.
- **`F-TIMING` (dev-test) and `F-REFERRAL` (holdout).** The first is care that has begun. The second is care that hasn't: a referral, or a booking.
- **`F-RESOLVED` (validation) and `F-EXPLAINED` (dev-test).** The first is a symptom that came and went by itself. The second is a finding, current or past, with a stated benign cause.
- **`F-VD-OPEN-START` (validation) and `F-VD-ANCHORED` (holdout).** The first is care since a season of the year. The second is care since a personal or life event.
- **`F-TIMING` (dev-test) and `F-SESSIONS-SO-FAR` (holdout).** Both carry the Storyboard B mechanism, so read #2 checks it too. The first states when care started; the second only counts sessions, with no dates. That is the generalization the holdout tests.

- **IDs are permanent.** A retired template keeps its row with status `retired`, and its ID is never reused.
- **The catalog is frozen** before the Week 9 comparison (experiment card F2, field 12), so what we learn about the verifier's errors can't reshape its test.
- **What B8.2 still does:**
  - maps each concept to criterion IDs once A5.2's criteria are fixed;
  - re-checks every `R` and `S`, especially the three refutations moved from `N` on Oct 30 (`NM-RF-02`, `NM-RF-04`, `NM-RF-05`) and `NM-CONS-04`, whose state was widened;
  - adds templates for any concept the criteria need. Prior or repeat imaging has none yet.
