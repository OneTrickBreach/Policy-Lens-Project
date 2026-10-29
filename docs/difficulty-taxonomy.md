# Difficulty taxonomy (B5.2)

Difficulty injection is a deliverable, not preprocessing (PLAN.md §9.3). This page fixes:
- what the note generator (B6.3) may plant;
- how each planted span is recorded in the case's `InjectionManifest` (`policylens/schemas/manifest.py`);
- how a silver label is derived from it (B7.1);
- the near-miss templates, with IDs and families, that keep dev and holdout template-disjoint (B8.2).

`tests/data/test_difficulty_taxonomy.py` checks this page against the schema:
- the injection and role names, and the silver stance and support values;
- the template catalog: IDs, concepts, families, gold treatments, status and the split.

**Labelers:** don't read this page before you have labeled the paper cases (`docs/labeling-guide.md` §2). It describes what the generator plants.

## Two layers

1. **What happened** comes from the Synthea record (`docs/specs/synthea-lbp-module.md`): whether there was a red flag, how many weeks of PT, whether surgery is being considered.
2. **What is written** comes from the generator and the case assembler:
   - the generator writes 1–3 notes per case from that record and applies this page's injections;
   - the case assembler (B6.4) chooses which rendered FHIR documents the case includes.

   An injection never changes what happened. It changes how, where, or whether the chart says it.

The manifest records the second layer, one `ManifestCriterion` per criterion of the tree. Every planted span is located verbatim in the case's documents and checked with `policylens.verify.span.check_manifest` before the case is written. A case whose planted text the model paraphrased is regenerated, never patched.

**The rendered record counts as documentation.** A rendered `CarePlan` with an 8-week period documents eight weeks of PT, whatever the notes say. So for a criterion whose injection is *not documented* or `VAGUE_DURATION`, B6.4 **withholds** the rendered resources that would settle it. It lists them in the case's `generator` field, under the key `withheld`, as comma-separated FHIR references. *(Proposed to Track C: `PARequest.generator` is `dict[str, str]`, so no schema change is needed, but the key should be agreed.)* This is the fragmented-care situation the spec's "known gaps" names: the care happened, and this chart doesn't show it.

## Injections

The `PlantedSpan.injection` values:

| Injection | What the generator does | Example | Tests |
|---|---|---|---|
| `NONE` | States a fact affirmatively, once | "Finished a nine-week course of PT, two visits a week, with no change in leg symptoms." | the baseline |
| `NEGATION` | States a fact as absent, with a negation cue (denies, no, without, negative for) | "No perineal numbness." "Negative for fever and night sweats." | stage 2 and retrieval: a negated mention must refute, never support |
| `VAGUE_DURATION` | Gives care with no checkable duration | "Went to therapy over the spring." | temporal criteria: duration must not be inferred |
| `CONTRADICTION` | Has one document claim what another document contradicts | Visit note: "did a full course of PT"; PT note or rendered record: "seen once for evaluation" | conflict handling → `NEEDS_JUDGMENT` |
| `BURIED` | Puts the deciding fact inside long copy-forward text that repeats near-identical blocks | One deciding sentence placed between repeated copy-forward blocks | retrieval recall |
| `NEAR_MISS` | Writes a span from a catalogued template: it names the right concept but doesn't establish the claim | see the template catalog | **stage 2 specifically** |

**Tagging rules (so the rates can be measured):**
- Every `REFUTING` span whose refutation rests on a negation cue is tagged `NEGATION`; affirmative spans are `NONE`. Negative red-flag screens are therefore `NEGATION` spans.
- A `VAGUE_DURATION` span always has role `NEAR_MISS` and a `VD-` template. It is never `SUPPORTING`, because a vague duration never establishes one.
- A `CONTRADICTION` criterion carries one `SUPPORTING` and one `REFUTING` span, both tagged `CONTRADICTION`, in **different documents**. Synthea doesn't model missed visits, so the contradicting side is either a generated PT note written from the record, or the rendered record itself (B6.2).

**Not documented** has no injection value. It is a criterion with `intended_status = "NOT_DOCUMENTED"` and no `SUPPORTING` or `REFUTING` span: no document in the case says it, in either direction, and any rendered resource that would has been withheld (above). It may still carry `NEAR_MISS` spans of the non-settling kind (treatment `N` below). It is what D-002 protects.
- **The record decides, not silence alone.** A record showing that no care happened, written into a note as "no PT to date", is `NOT_MET`.
- **The generator must never map "no care in the record" to `NOT_DOCUMENTED`.**

## Roles

The `PlantedSpan.role` values, and what each becomes in a silver `LabeledSpan`:

| Role | Meaning | Silver stance | Silver support |
|---|---|---|---|
| `SUPPORTING` | The span establishes the criterion's claim | `SUPPORTS` | `ENTAILED` |
| `REFUTING` | The span establishes the claim's negation | `REFUTES` | `ENTAILED` |
| `NEAR_MISS` | The span looks like support but establishes neither the claim nor its negation | `SUPPORTS` | `NOT_ENTAILED` |
| `DISTRACTOR` | Retrieval bait that mentions no care, treatment or finding relevant to any criterion (shared words only) | `none` | `none` |

- **Template IDs.** Every span whose role *or* injection is `NEAR_MISS` names its template (the schema enforces this).
- **A refuting near-miss** (treatment `R` in the catalog) is a template that also establishes the negation, given the record state it requires. It is planted with role `REFUTING`, injection `NEAR_MISS` and its template ID. Silver then reads it `REFUTES/ENTAILED`, as a person would. A naive system reads it as support.
- **The near-miss catch rate** must therefore be stance-aware: a planted near-miss is caught when the system doesn't accept it as a `SUPPORTS` span. *(Flagged to Track C, who owns the metric in C9.1.)*
- **A distractor** never realizes a catalogued template, from either side of the split. It is kept in the manifest for retrieval analysis and never becomes silver evidence.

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

- **Contradictions** are the exception: their `intended_status` is the truth of the Synthea record.
- **`NEEDS_JUDGMENT` in silver.** `ManifestCriterion.intended_status` has no `NEEDS_JUDGMENT`, so the silver status is **derived**:
  - any planted `CONTRADICTION` span makes it `NEEDS_JUDGMENT`;
  - so does a leaf typed `JUDGMENT` or `UNRESOLVABLE`;
  - otherwise it is `intended_status`.

  **Open: awaiting Track C.** Either this derivation rule stands, or `intended_status` gains `NEEDS_JUDGMENT` in a schema PR. B5.2 isn't done, and no B7.1 code is written against the rule, until Track C answers.
- **`JUDGMENT` and `UNRESOLVABLE` leaves** get no injections. The generator still writes them plainly (`NONE` spans with the usual roles), and `intended_status` holds what the chart shows. So their silver evidence matches what gold labelers mark (guide §3).

## Target rates

These are rates per case, over the gold and silver pools alike; the adversarial pool (B10.1) is built separately.

**Hard injections.** `VAGUE_DURATION`, `CONTRADICTION`, `BURIED`, `NEAR_MISS` and *not documented* (on a non-red-flag criterion) are the hard injections.
- A case gets 0–2 of them, on different criteria.
- `NONE`, `NEGATION` and red-flag screen silence are how the chart is written. They are style, not injections, and don't count toward the limit or the clean share.
- The shares below overlap, so they don't sum to 100%. B7.1 checks each one with a Wilson interval on the generated pools, and the datasheet reports them.

| Hard injection | Share of cases with at least one |
|---|---|
| none at all (clean case) | 25% |
| `NEAR_MISS` | 25% |
| not documented | 20% |
| `VAGUE_DURATION` | 15% |
| `BURIED` | 15% |
| `CONTRADICTION` | 10% |

**Writing style (measured, not capped):**
- **Red-flag screens.** In a case without a red flag, the red flags are written as a negative screen (`NEGATION`, `NOT_MET`) in 70% of cases. In the other 30% they are left unmentioned (`NOT_DOCUMENTED`).
- **Hard negations** are a `NEGATION` span on a non-red-flag criterion ("no therapy to date"). Target: 15% of cases.

**Red-flag leaves (D-021).**
- A present red flag is written affirmatively (`SUPPORTING`, `NONE`); an absent one is written as a negative screen (`NEGATION`) or left unmentioned.
- The only hard injection a red-flag leaf may get is `NEAR_MISS`, so a doubtful red flag is planted on purpose and never by accident.

## Near-miss templates

A template is a surface pattern the generator realizes in its own words, for one concept. The criterion IDs come from A5.2's draft. Until then templates are keyed by concept:
- `CONS`: conservative care of at least four weeks, without response;
- `RF`: red flags;
- `TX`: surgery or injection under consideration;
- `ORD`: a signed, dated order.

**Gold treatment** is what a labeler following the guide would mark, *given the required record state*:
- `N` (non-settling): `SUPPORTS/NOT_ENTAILED`, planted as role `NEAR_MISS`;
- `R` (refuting): `REFUTES/ENTAILED`, planted as role `REFUTING` with injection `NEAR_MISS`.

**Required record state.** The generator may use a template only when the Synthea record is in the state the "Requires" column names, so an injection never contradicts what happened. "Document" means the fact lives only in the documents (signatures), which Synthea doesn't model. Every `R` is re-checked against A5.2's claims in B8.2.

**The split is by family**, not by template. A family holds patterns similar enough in meaning that a system tuned on one would recognize the other. All of a family's templates sit on one side. A case uses only templates from its own split's side, which makes silver dev and silver holdout template-disjoint (PLAN.md §9.4). Gold follows the same rule, and B8.2 tests it.

The holdout side is listed here so the generator can use it. **Nobody tunes prompts, rules or verifiers on holdout-side families** (C10.3 trains on silver-dev pairs only). That rests on people keeping to it; nothing enforces it in code.

| ID | Concept | Family | Pattern | Requires | Gold | Split | Status |
|---|---|---|---|---|---|---|---|
| `NM-CONS-01` | CONS | `F-TIMING` | Care began only days ago ("first PT visit was two days ago") | all conservative care under 4 weeks | R | dev | active |
| `VD-02` | CONS | `F-UNSTATED` | No time at all ("has been doing stretches for a while") | any | N | dev | active |
| `VD-03` | CONS | `F-UNSTATED` | Season and a vague count ("a handful of therapy visits over the summer") | some PT | N | dev | active |
| `VD-04` | CONS | `F-UNSTATED` | Open-ended start ("on an anti-inflammatory since spring") | an NSAID course | N | dev | active |
| `NM-CONS-03` | CONS | `F-UNSTATED` | Symptom duration stated, care duration not ("seven weeks of pain; taking naproxen") | an NSAID course | N | dev | active |
| `NM-CONS-07` | CONS | `F-UNSTATED` | Medication as needed, no course ("acetaminophen when it flares") | any | N | dev | active |
| `NM-CONS-08` | CONS | `F-UNSTATED` | Care ongoing, length not stated ("continues with PT") | some PT | N | dev | active |
| `NM-CONS-02` | CONS | `F-REFERRAL` | A referral, with no attendance recorded ("referral placed to outpatient therapy") | any | N | holdout | active |
| `VD-01` | CONS | `F-REFERRAL` | A referral with only a month ("therapy referral sent in April") | any | N | holdout | active |
| `NM-CONS-04` | CONS | `F-REFERRAL` | Care booked but not begun ("PT evaluation booked for the 14th") | no conservative care begun | R | holdout | active |
| `NM-CONS-05` | CONS | `F-SCOPE` | Care for another body part ("six weeks of PT after her shoulder surgery") | any | N | holdout | active |
| `NM-CONS-06` | CONS | `F-SCOPE` | Care in an earlier episode ("had therapy for a back strain years ago") | any | N | holdout | active |
| `NM-TX-02` | TX | `F-SCOPE` | An injection or operation at another site ("cortisone shot in the hip in May") | any | N | holdout | active |
| `NM-TX-01` | TX | `F-NOPLAN` | The patient wonders aloud; no plan is made ("wonders if an operation would help; not discussed further") | no referral | N | dev | active |
| `NM-RF-03` | RF | `F-RESOLVED` | A transient sensory symptom, now resolved ("foot tingling last month, gone now") | no red flag | N | dev | active |
| `NM-RF-05` | RF | `F-CHRONIC` | Chronic, stable urinary symptoms ("nocturia for years, unchanged") | no red flag | N | dev | active |
| `NM-RF-07` | RF | `F-CHRONIC` | Pain tied to activity, not rest ("worse after yard work, eases with rest") | no red flag | N | dev | active |
| `NM-RF-01` | RF | `F-EXPLAINED` | A benign or screening finding ("benign skin lesion removed in 2023") | no red flag | N | holdout | active |
| `NM-RF-04` | RF | `F-EXPLAINED` | Intentional weight loss ("down eight pounds since starting a diet") | no red flag | N | holdout | active |
| `NM-RF-06` | RF | `F-EXPLAINED` | An unrelated fever, explained and resolved ("febrile with the flu in January, recovered") | no red flag | N | holdout | active |
| `NM-RF-08` | RF | `F-EXPLAINED` | Family, not personal, history of cancer ("father treated for lung cancer") | no red flag | N | holdout | active |
| `NM-RF-02` | RF | `F-MINOR-TRAUMA` | Minor trauma, no osteoporosis risk ("tripped on a curb; films negative; bone density normal") | no red flag | N | holdout | active |
| `NM-ORD-01` | ORD | `F-UNSIGNED` | Order entered, signature pending | document | R | dev | active |
| `NM-ORD-02` | ORD | `F-UNDATED` | Signature with no date | document | R | holdout | active |

- **IDs are permanent.** A retired template keeps its row with status `retired`, and its ID is never reused.
- **What B8.2 still does:**
  - maps each concept to criterion IDs once A5.2's criteria are fixed;
  - re-checks every `R`;
  - adds templates for any concept the criteria need. Prior or repeat imaging has none yet, though the module simulates a prior MRI in 10% of patients.
