# Difficulty taxonomy (B5.2)

Difficulty injection is a deliverable, not preprocessing (PLAN.md §9.3). This page fixes:
- what the note generator (B6.3) may plant;
- how each planted span is recorded in the case's `InjectionManifest` (`policylens/schemas/manifest.py`);
- how a silver label is derived from it (B7.1);
- the near-miss templates, with IDs, that keep silver dev and silver holdout disjoint (B8.2).

`tests/data/test_difficulty_taxonomy.py` checks the injection and role names below against the schema, and the template catalog's IDs and split assignment.

## Two layers

1. **What happened** comes from the Synthea record (`docs/specs/synthea-lbp-module.md`): whether there was a red flag, how many weeks of PT, whether surgery is being considered.
2. **What is written** comes from the generator. It writes 1–3 notes per case from that record, then applies this page's injections. An injection never changes what happened. It changes how, where, or whether the chart says it.

The manifest records the second layer, one `ManifestCriterion` per criterion of the tree. Every planted span is located verbatim in the generated text and checked with `policylens.verify.span.check_manifest` before the case is written. A case whose planted text the model paraphrased is regenerated, never patched.

## Injections

The `PlantedSpan.injection` values:

| Injection | What the generator does | Example | Tests |
|---|---|---|---|
| `NONE` | States the fact plainly, once | "Completed eight weeks of supervised physical therapy without relief." | the baseline; most spans |
| `NEGATION` | States a fact as absent, in the clinical idioms reviewers see | "Denies saddle anesthesia." "No bowel or bladder changes." | stage 2 and retrieval: a negated mention must refute, never support |
| `VAGUE_DURATION` | Gives care without a checkable duration or with only a month | "Referred to PT in March." "Has been doing exercises for a while." | temporal criteria: duration must not be inferred |
| `CONTRADICTION` | Has a note claim disagree with another document, usually the structured record | Note: "completed six weeks of PT"; PT record: "attended 2 of 12 visits" | conflict handling → `NEEDS_JUDGMENT` |
| `BURIED` | Puts the deciding fact inside long copy-forward text that repeats near-identical blocks | One "Interval update" line between three carried-forward HPI blocks | retrieval recall |
| `NEAR_MISS` | Writes a span that names the right concept but doesn't satisfy the criterion, from a catalogued template | "Started physical therapy last week" against ≥ 4 weeks | **stage 2 specifically** |

**Not documented** has no injection value. It is a criterion with `intended_status = "NOT_DOCUMENTED"` and no `SUPPORTING` or `REFUTING` span: the care may have happened in the Synthea record, but no document says so, in either direction. It may still carry `NEAR_MISS` or `DISTRACTOR` spans. It is what D-002 protects, and it must never be written as a refutation.

## Roles

The `PlantedSpan.role` values, and what each becomes in a silver `LabeledSpan`:

| Role | Meaning | Silver stance | Silver support |
|---|---|---|---|
| `SUPPORTING` | The span establishes the criterion's claim | `SUPPORTS` | `ENTAILED` |
| `REFUTING` | The span establishes the claim's negation | `REFUTES` | `ENTAILED` |
| `NEAR_MISS` | The span looks like support but doesn't establish the claim | `SUPPORTS` | `NOT_ENTAILED` |
| `DISTRACTOR` | It names the concept but bears on another criterion, body part or episode ("PT for her knee in 2019") | not a label span | — |

- **Template IDs.** Every span whose role *or* injection is `NEAR_MISS` names its template (the schema enforces this). A `VAGUE_DURATION` span planted as a near-miss uses a `VD-` template.
- **Distractors** are kept in the manifest for audit and for retrieval analysis, but never become silver evidence.

## Status rules (the generator checks these before writing a case)

| `intended_status` | Must have | Must not have |
|---|---|---|
| `MET` | ≥ 1 `SUPPORTING` | any `REFUTING` |
| `NOT_MET` | ≥ 1 `REFUTING` | any `SUPPORTING` |
| `NOT_DOCUMENTED` | — | any `SUPPORTING` or `REFUTING` |

- **Contradictions** are the exception. A `CONTRADICTION` criterion has a `SUPPORTING` and a `REFUTING` span, both with injection `CONTRADICTION`. Its `intended_status` is the truth of the Synthea record (usually `NOT_MET`).
- **`NEEDS_JUDGMENT` in silver.** `ManifestCriterion.intended_status` has no `NEEDS_JUDGMENT`, so the silver status is **derived**: any planted `CONTRADICTION` span makes the silver status `NEEDS_JUDGMENT`. Otherwise the silver status is `intended_status`. *(Proposed to Track C: either keep this derivation rule, or add `NEEDS_JUDGMENT` to `intended_status` in a schema PR.)*
- **`JUDGMENT` and `UNRESOLVABLE` leaves** get no injections. Their silver status is `NEEDS_JUDGMENT`, as gold derivation already treats them.

## Target rates

These are rates per case, over the gold and silver pools alike; the adversarial pool (B10.1) is built separately.
- **Injections per case.** A case gets 0–2 injections, on different criteria. Red-flag leaves (D-021) get only `NONE`, `NEGATION` and `NEAR_MISS`, so a doubtful red flag is planted on purpose and never by accident.
- **Shares.** The shares below overlap because one case can hold two injections, so they don't sum to 100%. B7.1 checks them on the generated pools (Wilson intervals), and the datasheet reports them.

| Injection | Share of cases with at least one |
|---|---|
| none at all (clean case) | 25% |
| `NEGATION` | 35% |
| `NEAR_MISS` | 25% |
| `VAGUE_DURATION` | 15% |
| `BURIED` | 15% |
| `CONTRADICTION` | 10% |
| not documented (a criterion with no direction either way) | 20% |

## Near-miss templates

A template is a surface pattern the generator is told to realize, in its own words, for one concept. The criterion IDs come from A5.2's draft. Until then templates are keyed by concept:
- `CONS`: conservative care of at least four weeks, without response;
- `RF`: red flags;
- `TX`: surgery or injection under consideration;
- `ORD`: a signed, dated order.

**The split** is fixed here, not at generation. A case's templates must all come from its split's side. That is what makes silver dev and silver holdout template-disjoint (PLAN.md §9.4), and B8.2 tests it. Gold cases follow the same rule.

| ID | Concept | Pattern | Split |
|---|---|---|---|
| `NM-CONS-01` | CONS | Care started recently ("started physical therapy last week") | dev |
| `NM-CONS-02` | CONS | Referral with no attendance recorded ("referred to physical therapy") | holdout |
| `NM-CONS-03` | CONS | Symptom duration stated, care duration not ("back pain for six weeks, taking ibuprofen") | dev |
| `NM-CONS-04` | CONS | Care scheduled in the future ("PT evaluation scheduled for next week") | holdout |
| `NM-CONS-05` | CONS | Care for another body part ("completed six weeks of PT for her knee") | dev |
| `NM-CONS-06` | CONS | Care in an earlier episode ("did PT for back pain in 2019") | holdout |
| `NM-CONS-07` | CONS | Medication as needed, no course ("ibuprofen as needed") | dev |
| `NM-CONS-08` | CONS | Care completed with a good response ("five weeks of PT, pain resolved") | holdout |
| `NM-RF-01` | RF | Benign or screening history ("benign colon polyps on screening") | dev |
| `NM-RF-02` | RF | Minor trauma, no osteoporosis risk ("slipped on a step; X-ray negative; DEXA normal") | holdout |
| `NM-RF-03` | RF | Transient deficit, resolved ("numbness in the thigh has resolved") | dev |
| `NM-RF-04` | RF | Intentional weight loss ("lost ten pounds on a diet") | holdout |
| `NM-RF-05` | RF | Chronic, stable urinary symptoms ("long-standing nocturia, unchanged") | dev |
| `NM-RF-06` | RF | Resolved unrelated fever ("fever with a cold last month, resolved") | holdout |
| `NM-RF-07` | RF | Night pain tied to position, not rest ("pain worse sitting in a recliner in the evening") | dev |
| `NM-RF-08` | RF | Family, not personal, history of cancer ("mother had breast cancer") | holdout |
| `NM-TX-01` | TX | Patient curiosity, not a plan ("asked whether surgery is ever needed") | dev |
| `NM-TX-02` | TX | Injection at another site ("knee injection last month") | holdout |
| `NM-ORD-01` | ORD | Order entered, signature pending | dev |
| `NM-ORD-02` | ORD | Signature with no date | holdout |
| `VD-01` | CONS | Month only, no attendance ("referred to PT in March") | dev |
| `VD-02` | CONS | No time at all ("has been doing exercises for a while") | holdout |
| `VD-03` | CONS | Season and a vague count ("tried PT a few times this summer") | dev |
| `VD-04` | CONS | Open-ended start ("on NSAIDs since the spring") | holdout |

- **IDs are permanent.** A retired template keeps its ID and is marked retired, never reused.
- **B8.2** finalizes the catalog, once A5.2's criteria are fixed: it maps each concept to criterion IDs and adds any templates the criteria need.
