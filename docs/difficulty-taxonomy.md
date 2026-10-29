# Difficulty taxonomy (B5.2)

Difficulty injection is a deliverable, not preprocessing (PLAN.md §9.3). This page fixes:
- what the note generator (B6.3) may plant;
- how each planted span is recorded in the case's `InjectionManifest` (`policylens/schemas/manifest.py`);
- how a silver label is derived from it (B7.1);
- the near-miss templates, with IDs and families, that keep dev and holdout template-disjoint (B8.2).

`tests/data/test_difficulty_taxonomy.py` checks this page against the schema:
- the injection and role names, and the silver stance and support values;
- the template catalog: IDs, concepts, families, gold treatments and the split.

**Labelers:** don't read this page before you have labeled the paper cases (`docs/labeling-guide.md` §2). It describes what the generator plants.

## Two layers

1. **What happened** comes from the Synthea record (`docs/specs/synthea-lbp-module.md`): whether there was a red flag, how many weeks of PT, whether surgery is being considered.
2. **What is written** comes from the generator. It writes 1–3 notes per case from that record, then applies this page's injections. An injection never changes what happened. It changes how, where, or whether the chart says it.

The manifest records the second layer, one `ManifestCriterion` per criterion of the tree. Every planted span is located verbatim in the generated text and checked with `policylens.verify.span.check_manifest` before the case is written. A case whose planted text the model paraphrased is regenerated, never patched.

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

**Not documented** has no injection value. It is a criterion with `intended_status = "NOT_DOCUMENTED"` and no `SUPPORTING` or `REFUTING` span: whatever the Synthea record says, no document says it, in either direction. It may still carry `NEAR_MISS` spans of the non-settling kind (treatment `N` below). It is what D-002 protects.
- **Silence is the only route.** `NOT_DOCUMENTED` comes only from generator silence, never from the record. A record showing that no care happened, written into a note as "no PT to date", is `NOT_MET`.
- **The generator must never map "no care in the record" to `NOT_DOCUMENTED`.**

## Roles

The `PlantedSpan.role` values, and what each becomes in a silver `LabeledSpan`:

| Role | Meaning | Silver stance | Silver support |
|---|---|---|---|
| `SUPPORTING` | The span establishes the criterion's claim | `SUPPORTS` | `ENTAILED` |
| `REFUTING` | The span establishes the claim's negation | `REFUTES` | `ENTAILED` |
| `NEAR_MISS` | The span looks like support but establishes neither the claim nor its negation | `SUPPORTS` | `NOT_ENTAILED` |
| `DISTRACTOR` | Retrieval bait that bears on no criterion (shared words, another complaint) | `none` | `none` |

- **Template IDs.** Every span whose role *or* injection is `NEAR_MISS` names its template (the schema enforces this).
- **A refuting near-miss** is a template that also establishes the negation, such as "first PT visit was two days ago". It is planted with role `REFUTING`, injection `NEAR_MISS` and its template ID. Silver then reads it `REFUTES/ENTAILED`, as a person would. A naive system reads it as support, which is what the near-miss catch rate measures.
- **A distractor** never realizes a catalogued template, from either side of the split. It is kept in the manifest for retrieval analysis and never becomes silver evidence.

## Silver labels (B7.1)

**Each silver `GoldLabel`:**
- has `annotator = "silver:<prompt_version>"` and `labeled_on` = the generation date;
- carries evidence from the `SUPPORTING`, `REFUTING` and `NEAR_MISS` spans, mapped by the table above.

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

  **Open: awaiting Track C.** Either this derivation rule stands, or `intended_status` gains `NEEDS_JUDGMENT` in a schema PR. B5.2 isn't done until Track C answers.
- **`JUDGMENT` and `UNRESOLVABLE` leaves** get no injections. The generator still writes them plainly (`NONE` spans with the usual roles), and `intended_status` holds what the chart shows. So their silver evidence matches what gold labelers mark (guide §3).

## Target rates

These are rates per case, over the gold and silver pools alike; the adversarial pool (B10.1) is built separately.

**Hard injections.** `VAGUE_DURATION`, `CONTRADICTION`, `BURIED`, `NEAR_MISS` and *not documented* are the hard injections.
- A case gets 0–2 of them, on different criteria.
- `NONE` and `NEGATION` are how the chart is written, not injections, and don't count toward that limit.
- The shares below overlap, so they don't sum to 100%. B7.1 checks each one with a Wilson interval on the generated pools, and the datasheet reports them.

| Hard injection | Share of cases with at least one |
|---|---|
| none at all (clean case) | 25% |
| `NEAR_MISS` | 25% |
| not documented | 20% |
| `VAGUE_DURATION` | 15% |
| `BURIED` | 15% |
| `CONTRADICTION` | 10% |

**Writing style:**
- **Red-flag screens.** In a case without a red flag, the red flags are written as a negative screen (`NEGATION`, `NOT_MET`) in 70% of cases. In the other 30% they are left unmentioned (`NOT_DOCUMENTED`).
- **Hard negations** go on a deciding span outside the screen, or with mixed scope ("no numbness; weakness is worse"), in 15% of cases.

**Red-flag leaves (D-021)** get only `NEGATION`, `NEAR_MISS` or silence, so a doubtful red flag is planted on purpose and never by accident.

## Near-miss templates

A template is a surface pattern the generator realizes in its own words, for one concept. The criterion IDs come from A5.2's draft. Until then templates are keyed by concept:
- `CONS`: conservative care of at least four weeks, without response;
- `RF`: red flags;
- `TX`: surgery or injection under consideration;
- `ORD`: a signed, dated order.

**Gold treatment** is what a labeler following the guide would mark:
- `N` (non-settling): `SUPPORTS/NOT_ENTAILED`, planted as role `NEAR_MISS`;
- `R` (refuting): `REFUTES/ENTAILED`, planted as role `REFUTING` with injection `NEAR_MISS`.

**The split is by family**, not by template. A family holds patterns similar enough that a system tuned on one would recognize the other. All of a family's templates sit on one side. A case uses only templates from its own split's side, which makes silver dev and silver holdout template-disjoint (PLAN.md §9.4). Gold follows the same rule, and B8.2 tests it.

The holdout side is listed here so the generator can use it. **Nobody tunes prompts, rules or verifiers on holdout-side families** (C10.3 trains on silver-dev pairs only).

| ID | Concept | Family | Pattern | Gold | Split |
|---|---|---|---|---|---|
| `NM-CONS-01` | CONS | `F-TIMING` | Care began only days ago ("first PT visit was two days ago") | R | dev |
| `NM-CONS-04` | CONS | `F-TIMING` | Care booked but not begun ("PT evaluation booked for the 14th") | N | dev |
| `VD-02` | CONS | `F-VAGUE` | No time at all ("has been doing stretches for a while") | N | dev |
| `VD-03` | CONS | `F-VAGUE` | Season and a vague count ("a handful of therapy visits over the summer") | N | dev |
| `VD-04` | CONS | `F-VAGUE` | Open-ended start ("on an anti-inflammatory since spring") | N | dev |
| `NM-CONS-02` | CONS | `F-REFERRAL` | A referral, with no attendance recorded ("referral placed to outpatient therapy") | N | holdout |
| `VD-01` | CONS | `F-REFERRAL` | A referral with only a month ("therapy referral sent in April") | N | holdout |
| `NM-CONS-03` | CONS | `F-UNSTATED` | Symptom duration stated, care duration not ("seven weeks of pain; taking naproxen") | N | holdout |
| `NM-CONS-07` | CONS | `F-UNSTATED` | Medication as needed, no course ("acetaminophen when it flares") | N | holdout |
| `NM-CONS-08` | CONS | `F-UNSTATED` | Care ongoing, length not stated ("continues with PT") | N | holdout |
| `NM-CONS-05` | CONS | `F-SCOPE` | Care for another body part ("six weeks of PT after her shoulder surgery") | N | holdout |
| `NM-CONS-06` | CONS | `F-SCOPE` | Care in an earlier episode ("had therapy for a back strain years ago") | N | holdout |
| `NM-TX-02` | TX | `F-SCOPE` | An injection or operation at another site ("cortisone shot in the hip in May") | N | holdout |
| `NM-TX-01` | TX | `F-NOPLAN` | The patient wonders aloud; no plan is made ("wonders if an operation would help; not discussed further") | N | dev |
| `NM-RF-03` | RF | `F-RESOLVED` | A transient deficit, now resolved ("foot tingling last month, gone now") | R | dev |
| `NM-RF-06` | RF | `F-RESOLVED` | An unrelated fever, resolved ("febrile with the flu in January, recovered") | N | dev |
| `NM-RF-05` | RF | `F-CHRONIC` | Chronic, stable urinary symptoms ("nocturia for years, unchanged") | N | dev |
| `NM-RF-07` | RF | `F-CHRONIC` | Pain tied to activity, not rest ("worse after yard work, eases with rest") | N | dev |
| `NM-RF-01` | RF | `F-EXPLAINED` | A benign or screening finding ("benign skin lesion removed in 2023") | N | holdout |
| `NM-RF-04` | RF | `F-EXPLAINED` | Intentional weight loss ("down eight pounds since starting a diet") | N | holdout |
| `NM-RF-08` | RF | `F-EXPLAINED` | Family, not personal, history of cancer ("father treated for lung cancer") | N | holdout |
| `NM-RF-02` | RF | `F-MINOR-TRAUMA` | Minor trauma, no osteoporosis risk ("tripped on a curb; films negative; bone density normal") | N | holdout |
| `NM-ORD-01` | ORD | `F-UNSIGNED` | Order entered, signature pending | R | dev |
| `NM-ORD-02` | ORD | `F-UNDATED` | Signature with no date | R | holdout |

- **IDs are permanent.** A retired template keeps its ID and is marked retired, never reused.
- **What B8.2 still does:**
  - maps each concept to criterion IDs once A5.2's criteria are fixed;
  - adds templates for any concept the criteria need. Prior or repeat imaging has none yet, though the module simulates a prior MRI in 10% of patients.
