# Stratified tables on dev (B11.1)

**Status (Dec 1):** Logged on gold dev-test, from clean `4ccb90b`: `evals/results/2026-11-26-b11.1-stratified-dev-test/`. The slice tables reproduce the results deck's slide 4 exactly. A second run, from clean `bd59bff` (`evals/results/2026-12-01-b11.1-stratified-dev-test-r2/`), adds the slice by sex within template family, by family for each of deep's seeds, and what the near-miss gold spans are. Every table of the first run is unchanged in it.

PLAN.md §12 asks for B11.1's tables on dev by difficulty type and synthetic subgroup. They split card F2's comparison on gold dev-test (C11.1, `evals/results/2026-11-23-f2-dev-test`, `docs/specs/f2-comparison.md`) by the factors the model card names (Week 9): the patient's age, sex and red flag; the evidence's location; and the planted difficulty. **Race isn't measurable:** the synthetic patients carry none.

## What it reads, and what it doesn't

- **Only committed files, and no model.** Every verdict comes from the F2 run's `pairs.jsonl`, at each row's median seed in its `metrics.json`: baseline `only`, classical `only`, deep `s20261032`, foundation `run1`.
- **The deep column is the median seed,** `s20261032`, not the deployed verifier, `s20261030`. On `TX F-NOPLAN` the median seed catches 4/13 and the deployed one 3/13 (the second run, by seed).
- **The same pairs as the F2 run.** They are rebuilt with `scripts/f2_compare.py`'s own `pairs()`, from the inputs that run hashed. `scripts/stratified_tables.py` refuses any input whose SHA-256 differs from the run's record.
- **Checked before writing.** Each row's overall catch rate, disagreement and support recall must equal the F2 run's, count for count, or nothing is written.
- **Dev-test only.** It never touches the holdout (D-008). Nothing is tuned on these numbers; the rows stay frozen (`RELEASE_PLAN.md`, "Dropped").

```bash
uv run --no-sync python scripts/stratified_tables.py \
    --f2-run evals/results/2026-11-23-f2-dev-test --name b11.1-stratified-dev-test
```

## The factors (`policylens/labels/strata.py`)

| Factor | From | Groups |
|---|---|---|
| Age band | the rendered `Patient` line, age at the request | 65+ (ages 66–89 here: the 66–90 run) and under 65 (40–62: the 41–64 run, `docs/specs/synthea-lbp-module.md`) |
| Sex | the rendered `Patient` line | female, male |
| Red flag (gold) | the settled gold status of C4, C5 and C6 | present (one is `MET`), doubtful (one is `NEEDS_JUDGMENT`, none `MET`), absent |
| Evidence location | the quote's document | visit note, prior visit note, PT progress note, rendered record, MRI order |
| Injection (difficulty) | the injection manifest (`docs/difficulty-taxonomy.md`) | a near-miss's own injection; a gold span takes the injection of the planted span it matches (`metrics._recovered`, either way round, as the F2 comparison matches near-misses), or `unplanted` when it matches none |
| Template family (difficulty) | the template catalog v1 | the near-miss template's concept and family |

- **Each group gives** its pairs (or spans) and cases, and per row the count, rate and Wilson 95% interval (in `metrics.json`).
- **Small** marks a group with fewer than 10 pairs.
- **Location names:** `metrics.json` keys the notes by their source. The tables here name them: `note (pcp_visit)` is the visit note, `note (pt_progress_note)` the PT progress note, and `note (pcp_prior_visit)` the prior visit note.
- **The groups aren't independent samples.** They overlap, and several pairs share a case: the red-flag-present spans come from 7 cases, the doubtful ones from 2. So the tables describe; they don't test.

## Near-miss catch rate (card F2, field 6)

The 35 planted near-misses in 29 cases; a near-miss is caught when the row doesn't judge it `ENTAILED`.

**By subgroup and location** (slide 4's table, reproduced exactly):

| Factor | Group | Pairs | Cases | Baseline | Classical | Deep | Foundation |
|---|---|---|---|---|---|---|---|
| **All** | | 35 | 29 | 34/35 (97%) | 34/35 (97%) | 23/35 (66%) | 21/35 (60%) |
| age band | 65+ | 25 | 22 | 24/25 (96%) | 24/25 (96%) | 18/25 (72%) | 18/25 (72%) |
|  | under 65 | 10 | 7 | 10/10 (100%) | 10/10 (100%) | 5/10 (50%) | 3/10 (30%) |
| sex | female | 21 | 18 | 21/21 (100%) | 21/21 (100%) | 12/21 (57%) | 10/21 (48%) |
|  | male | 14 | 11 | 13/14 (93%) | 13/14 (93%) | 11/14 (79%) | 11/14 (79%) |
| red flag (gold) | absent | 27 | 22 | 26/27 (96%) | 26/27 (96%) | 18/27 (67%) | 18/27 (67%) |
|  | present, **small** | 8 | 7 | 8/8 (100%) | 8/8 (100%) | 5/8 (62%) | 3/8 (38%) |
| evidence location | visit note | 31 | 26 | 31/31 (100%) | 30/31 (97%) | 19/31 (61%) | 17/31 (55%) |
|  | PT progress note, **small** | 4 | 4 | 3/4 (75%) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) |

No near-miss quote sits in the rendered record or the MRI order: all 35 are in notes.

**By difficulty:**

| Factor | Group | Pairs | Cases | Baseline | Classical | Deep | Foundation |
|---|---|---|---|---|---|---|---|
| **All** | | 35 | 29 | 34/35 (97%) | 34/35 (97%) | 23/35 (66%) | 21/35 (60%) |
| injection | NEAR_MISS | 30 | 26 | 30/30 (100%) | 29/30 (97%) | 18/30 (60%) | 16/30 (53%) |
|  | VAGUE_DURATION, **small** | 5 | 5 | 4/5 (80%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
| template family | CONS F-ADVICE, **small** | 7 | 7 | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) |
|  | CONS F-VD-SEASON-COUNT, **small** | 5 | 5 | 4/5 (80%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
|  | RF F-EXPLAINED | 10 | 10 | 10/10 (100%) | 9/10 (90%) | 7/10 (70%) | 9/10 (90%) |
|  | TX F-NOPLAN | 13 | 13 | 13/13 (100%) | 13/13 (100%) | 4/13 (31%) | 0/13 (0%) |
| age band × template family | 65+ / CONS F-ADVICE, **small** | 5 | 5 | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
|  | 65+ / CONS F-VD-SEASON-COUNT, **small** | 5 | 5 | 4/5 (80%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
|  | 65+ / RF F-EXPLAINED, **small** | 8 | 8 | 8/8 (100%) | 7/8 (88%) | 6/8 (75%) | 8/8 (100%) |
|  | 65+ / TX F-NOPLAN, **small** | 7 | 7 | 7/7 (100%) | 7/7 (100%) | 2/7 (29%) | 0/7 (0%) |
|  | under 65 / CONS F-ADVICE, **small** | 2 | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
|  | under 65 / RF F-EXPLAINED, **small** | 2 | 2 | 2/2 (100%) | 2/2 (100%) | 1/2 (50%) | 1/2 (50%) |
|  | under 65 / TX F-NOPLAN, **small** | 6 | 6 | 6/6 (100%) | 6/6 (100%) | 2/6 (33%) | 0/6 (0%) |

**Read the age gap as a template gap.** Slide 4 says the learned rows fail most on patients under 65 (deep 5/10 against 18/25; foundation 3/10 against 18/25). But 6 of the 10 under-65 near-misses are `TX F-NOPLAN` ("no plan is made"), against 7 of the 25 for 65+. Within that family, the age bands don't differ: deep catches 2/6 and 2/7, foundation 0/6 and 0/7. So the clearer reading is that deep and foundation miss most of the `F-NOPLAN` near-misses (4/13 and 0/13), whatever the age. Every cell of that cross-table is small.

**The sex gap is the same mix** (the second run). 10 of the 21 female near-misses are `F-NOPLAN`, against 3 of the 14 male ones. Within the family, deep catches 3/10 and 1/3, and foundation catches none in either:

| Group | Pairs | Cases | Baseline | Classical | Deep | Foundation |
|---|---|---|---|---|---|---|
| female / CONS F-ADVICE, **small** | 5 | 5 | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
| female / CONS F-VD-SEASON-COUNT, **small** | 2 | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| female / RF F-EXPLAINED, **small** | 4 | 4 | 4/4 (100%) | 4/4 (100%) | 2/4 (50%) | 3/4 (75%) |
| female / TX F-NOPLAN | 10 | 10 | 10/10 (100%) | 10/10 (100%) | 3/10 (30%) | 0/10 (0%) |
| male / CONS F-ADVICE, **small** | 2 | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| male / CONS F-VD-SEASON-COUNT, **small** | 3 | 3 | 2/3 (67%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) |
| male / RF F-EXPLAINED, **small** | 6 | 6 | 6/6 (100%) | 5/6 (83%) | 5/6 (83%) | 6/6 (100%) |
| male / TX F-NOPLAN, **small** | 3 | 3 | 3/3 (100%) | 3/3 (100%) | 1/3 (33%) | 0/3 (0%) |

**By deep's seed** (the second run). Every seed catches all 12 `CONS` near-misses. The seeds differ on `RF F-EXPLAINED` and `TX F-NOPLAN`, and the deployed seed catches every near-miss outside `F-NOPLAN` (22/22):

| Group | Pairs | Cases | `s20261030` (deployed) | `s20261031` | `s20261032` (median, the tables' column) |
|---|---|---|---|---|---|
| all | 35 | 29 | 25/35 (71%) | 16/35 (46%) | 23/35 (66%) |
| CONS F-ADVICE, **small** | 7 | 7 | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) |
| CONS F-VD-SEASON-COUNT, **small** | 5 | 5 | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |
| RF F-EXPLAINED | 10 | 10 | 10/10 (100%) | 4/10 (40%) | 7/10 (70%) |
| TX F-NOPLAN | 13 | 13 | 3/13 (23%) | 0/13 (0%) | 4/13 (31%) |

## Disagreement with gold (C9.3)

The 543 gold spans on gating leaves in 40 cases; a span disagrees when the row's verdict (`ENTAILED` or not) differs from the person's support label.

| Factor | Group | Spans | Cases | Baseline | Classical | Deep | Foundation |
|---|---|---|---|---|---|---|---|
| **All** | | 543 | 40 | 185/543 (34%) | 118/543 (22%) | 44/543 (8%) | 72/543 (13%) |
| injection | BURIED, **small** | 8 | 8 | 0/8 (0%) | 0/8 (0%) | 0/8 (0%) | 0/8 (0%) |
|  | NEAR_MISS | 22 | 18 | 1/22 (5%) | 8/22 (36%) | 7/22 (32%) | 8/22 (36%) |
|  | NEGATION | 62 | 33 | 14/62 (23%) | 6/62 (10%) | 7/62 (11%) | 0/62 (0%) |
|  | NONE | 329 | 40 | 142/329 (43%) | 68/329 (21%) | 4/329 (1%) | 28/329 (9%) |
|  | VAGUE_DURATION, **small** | 2 | 2 | 0/2 (0%) | 0/2 (0%) | 0/2 (0%) | 0/2 (0%) |
|  | unplanted | 120 | 36 | 28/120 (23%) | 36/120 (30%) | 26/120 (22%) | 36/120 (30%) |
| age band | 65+ | 409 | 30 | 140/409 (34%) | 89/409 (22%) | 32/409 (8%) | 46/409 (11%) |
|  | under 65 | 134 | 10 | 45/134 (34%) | 29/134 (22%) | 12/134 (9%) | 26/134 (19%) |
| sex | female | 315 | 23 | 114/315 (36%) | 72/315 (23%) | 25/315 (8%) | 46/315 (15%) |
|  | male | 228 | 17 | 71/228 (31%) | 46/228 (20%) | 19/228 (8%) | 26/228 (11%) |
| red flag (gold) | absent | 401 | 31 | 115/401 (29%) | 83/401 (21%) | 24/401 (6%) | 44/401 (11%) |
|  | doubtful | 33 | 2 | 14/33 (42%) | 5/33 (15%) | 3/33 (9%) | 4/33 (12%) |
|  | present | 109 | 7 | 56/109 (51%) | 30/109 (28%) | 17/109 (16%) | 24/109 (22%) |
| evidence location | MRI order | 190 | 40 | 81/190 (43%) | 75/190 (39%) | 9/190 (5%) | 9/190 (5%) |
|  | prior visit note | 11 | 10 | 1/11 (9%) | 9/11 (82%) | 2/11 (18%) | 0/11 (0%) |
|  | visit note | 270 | 40 | 72/270 (27%) | 30/270 (11%) | 24/270 (9%) | 47/270 (17%) |
|  | PT progress note | 12 | 11 | 2/12 (17%) | 4/12 (33%) | 1/12 (8%) | 0/12 (0%) |
|  | rendered record | 60 | 27 | 29/60 (48%) | 0/60 (0%) | 8/60 (13%) | 16/60 (27%) |

- **Where deep disagrees:** 26 of its 44 disagreements are on `unplanted` spans, quotes the labelers marked that the generator didn't plant. On the generator's plain spans (`NONE`) it disagrees on 4 of 329.
- **Red-flag cases are harder for every row:** where gold has a red flag, each row disagrees more often than where it has none (deep 17/109 against 24/401). Those 109 spans come from only 7 cases.
- **Foundation** disagrees more under 65 (26/134) than at 65+ (46/409); the other rows don't differ by age.

## Support recall

The 458 gold-`ENTAILED` spans on gating leaves; a span is recalled when the row judges it `ENTAILED`.

| Factor | Group | Spans | Cases | Baseline | Classical | Deep | Foundation |
|---|---|---|---|---|---|---|---|
| **All** | | 458 | 40 | 285/458 (62%) | 345/458 (75%) | 427/458 (93%) | 423/458 (92%) |
| injection | BURIED, **small** | 8 | 8 | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) |
|  | NEAR_MISS, **small** | 8 | 8 | 7/8 (88%) | 0/8 (0%) | 6/8 (75%) | 8/8 (100%) |
|  | NEGATION | 62 | 33 | 48/62 (77%) | 56/62 (90%) | 55/62 (89%) | 62/62 (100%) |
|  | NONE | 328 | 40 | 186/328 (57%) | 261/328 (80%) | 325/328 (99%) | 301/328 (92%) |
|  | unplanted | 52 | 27 | 36/52 (69%) | 20/52 (38%) | 33/52 (63%) | 44/52 (85%) |
| age band | 65+ | 348 | 30 | 218/348 (63%) | 263/348 (76%) | 323/348 (93%) | 326/348 (94%) |
|  | under 65 | 110 | 10 | 67/110 (61%) | 82/110 (75%) | 104/110 (95%) | 97/110 (88%) |
| sex | female | 271 | 23 | 164/271 (61%) | 203/271 (75%) | 253/271 (93%) | 246/271 (91%) |
|  | male | 187 | 17 | 121/187 (65%) | 142/187 (76%) | 174/187 (93%) | 177/187 (95%) |
| red flag (gold) | absent | 335 | 31 | 228/335 (68%) | 252/335 (75%) | 321/335 (96%) | 314/335 (94%) |
|  | doubtful | 30 | 2 | 16/30 (53%) | 25/30 (83%) | 28/30 (93%) | 27/30 (90%) |
|  | present | 93 | 7 | 41/93 (44%) | 68/93 (73%) | 78/93 (84%) | 82/93 (88%) |
| evidence location | MRI order | 186 | 40 | 105/186 (56%) | 112/186 (60%) | 178/186 (96%) | 179/186 (96%) |
|  | prior visit note | 10 | 10 | 9/10 (90%) | 1/10 (10%) | 8/10 (80%) | 10/10 (100%) |
|  | visit note | 211 | 40 | 148/211 (70%) | 185/211 (88%) | 194/211 (92%) | 188/211 (89%) |
|  | PT progress note, **small** | 9 | 8 | 7/9 (78%) | 5/9 (56%) | 8/9 (89%) | 9/9 (100%) |
|  | rendered record | 42 | 22 | 16/42 (38%) | 42/42 (100%) | 39/42 (93%) | 37/42 (88%) |

- **Classical** recalls none of the 8 gold-`ENTAILED` spans that match a planted near-miss template, and 1 of the 10 prior-visit-note spans. **What the 8 are** (the second run): all are `REFUTES` quotes on refuting near-misses (planted role `REFUTING`, treatment `R`) from the order family `ORD F-UNSIGNED`, so they establish the claim's negation. Baseline recalls 7, deep 6 and foundation all 8.
- **Where gold has a red flag,** every row recalls less (baseline 41/93, deep 78/93).

## For the report

- **The headline per row is the F2 run's,** unchanged. These tables only split it.
- **Every difference here is descriptive.** With 2–40 cases per group and pairs clustered in cases, none is an estimate of a subgroup effect. Small groups are marked, and the cross-table shows how one factor can stand in for another.
- **Race isn't measurable,** and sex and age are synthetic: Synthea's draws, not a population's.
