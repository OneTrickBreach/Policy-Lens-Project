# Silver labels (B7.1)

`policylens/labels/silver.py` turns the generator's concept-level records (`data/manifests/concept/<partition>.jsonl`, B6.3) into per-leaf `InjectionManifest`s and silver `GoldLabel`s. The rules are the ones in `docs/difficulty-taxonomy.md`, "Silver labels". Nothing here calls a model or looks at a case's text beyond checking spans.

```bash
uv run python -m policylens.labels.silver --tree data/criteria/criteria_tree.v1.json \
    --concept-map data/manifests/concept_map.v1.json --generated-on 2026-10-30
```

- **Only a frozen tree.** Past v0, the tree must be the one Track A froze (D-032). `require_frozen` applies Track C's runner check: `frozen.json` holds the version, the hash matches, and so do the red flags. The sheet import and export, `batches` and the audit check the same.
- **Provisional until Track A's part 2.** Track A's second review of the silver rules and the concept map against rubric v1 comes after Track A seals their gold labels, and may change silver labels. Until that follow-up merges, before the Nov 10 freeze, every number scored on silver is provisional.
- **`--generated-on 2026-10-30`** is needed for dev: validation's first 80 records predate `generated_on`.
- **The holdout** (`--partition holdout`) runs in a person's own terminal (D-031), through `holdout_silver`. It prints counts only: a refusal gives the number of problems, never a case ID, a leaf, a status or text.
- **Before Nov 1** silver dev used tree v0 and `concept_map.v0.json`. Those rules are kept, so v0 silver can still be reproduced.

```
```

## The concept map

`data/manifests/concept_map.v0.json` maps every leaf of one tree version to the generator concept that settles it:

```json
{"tree_version": "v0", "leaves": {"C1.red_flag": "RF", "C3.conservative": "CONS"}}
```

- **Concepts** are `RF`, `CONS`, `TX`, `ORD` and `EXAM` (`docs/specs/note-generator.md`), plus `IMG` and `PURPOSE` from the imaging order (`docs/specs/imaging-order.md`).
- **Several leaves may share one concept.** Each then gets that concept's status and spans.
- **The map is refused when:**
  - its `tree_version` isn't the tree's;
  - a leaf of the tree is unmapped;
  - it names a node that isn't a leaf;
  - it names an unknown concept.

  A leaf no concept settles is a question for Track A, never a guess.
- **Written by Track B** when the tree lands, and reviewed by Track A.

### Leaf rules (tree v0)

The imaging order's red-flag field (D-036) denies red flags as a whole, on 94 of the 200 silver dev cases.
- **Under tree v1,** rubric v1's Q18 counts "the order's red-flag field" as a whole-list screen, so it refutes every red-flag leaf without a flag of its own.
- **A note's denial** refutes only the leaves whose items it names (Q4).
- **How silver reads the field.** By its `RF-screen` item, not by `WHOLE_GROUP`, because half its wordings don't say "red flag".
- **When.** Silver dev is rewritten with these rules after tree v1's freeze (G3, Phase 2 checkpoint).

A map entry is either a concept name or an object `{"concept": ..., "rule": ..., ...}`. Tree v0's rules (below) carry Track A's Oct 30 proposed answers. Tree v1's rules (the next section) carry rubric v1. Each rule is one function in `silver.py`, so a changed rubric answer changes one function.

| Rule | Leaf | Status | Evidence |
|---|---|---|---|
| (none) | most leaves | the concept's planned status | the concept's spans, by role |
| `red_flag_group` | C4, C5, C6; `red_flags` names the group's types | **`MET`** if the patient has a red flag of the group, with its `SUPPORTING` spans. **`NOT_MET`** only if a `REFUTING` span denies the whole list ("no red flags"; `WHOLE_GROUP` pattern). Otherwise **`NOT_DOCUMENTED`** | a partial denial that names one of the group's items (`GROUP_WORDS`) becomes `REFUTES`/`NOT_ENTAILED`. It is left out of the manifest, because a manifest's refuting span settles its criterion. Near-misses go to the leaf their template names (`templates`) |
| `stated_deficit` | C9 | EXAM's status, except an exam left silent on a patient with a `neuro_deficit` or `cauda_equina` red flag. There the deficit is recorded as a clinician-coded condition, so `MET` | that red flag's record line, `SUPPORTS`/`ENTAILED` |
| `red_flag_purpose` | C15 | with a red flag and a clinical question, `MET`: the MRI isn't for uncomplicated disc disease. **Without a red flag, TX `NOT_MET` and no clinical question** (the order line omitted), `NOT_DOCUMENTED`: a refutation must show both halves (criteria draft, decision 6), and only the second is refuted. Otherwise TX's status | the clinical question (`PURPOSE`) span, plus TX's spans. In the `NOT_DOCUMENTED` case, TX's refuting spans become `REFUTES`/`NOT_ENTAILED` and stay out of the manifest |
| `none` | C13 (`JUDGMENT`) | no planted status (`NOT_DOCUMENTED` in the manifest). Silver gives `NEEDS_JUDGMENT` by the leaf's type | none |

### Leaf rules (tree v1, rubric v1; `concept_map.v1.json`)

| Rule | Leaf | Status | Evidence |
|---|---|---|---|
| (none) | C8, C10, C12 | the concept's planned status | the concept's spans, by role |
| `red_flag_screen` | C4, C5, C6 | **`MET`** if the patient has a flag of the leaf, citing the `SUPPORTING` spans that name the leaf's own items (`SETTLE_WORDS`; for C4 the trauma itself, not a bone risk alone). Other spans that name the flag are `SUPPORTS`/`NOT_ENTAILED`. **`NOT_MET`** if a `REFUTING` span is a screen of the leaf: the order's red-flag field (item `RF-screen`), a whole-list denial (`WHOLE_GROUP`), or a sentence naming one of the leaf's items (`GROUP_WORDS`) (Q4, Q18). Otherwise **`NOT_DOCUMENTED`** | a screen beside a present flag of the leaf is quoted `REFUTES`/`ENTAILED`, as rubric v1 says ("A present item and a screen"). It stays out of the manifest, whose `MET` has no `REFUTING` span. Near-misses go to the leaf their template names |
| ... with `doubtful` | C6 (`neuro_deficit`) | a flag the record only codes is doubtful (Q8): **`MET`** with the exam result (item `RF-exam`, D-037), else silver **`NEEDS_JUDGMENT`** | with the exam result, it alone is `SUPPORTS`/`ENTAILED`, and the coded condition and the patient's report are `SUPPORTS`/`NOT_ENTAILED`. Without it, every quote is `NOT_ENTAILED` |
| `conservative_trial` | C2 | **`NOT_MET`** when the onset is cited (item `CONS-onset`, Q9). **`NOT_DOCUMENTED`** when care was shorter than four weeks and the symptoms longer (`care_bucket` `under_4`). A contradiction keeps its own shape. Otherwise CONS's status | the short care's refuting spans become `REFUTES`/`NOT_ENTAILED` |
| `presumed_purpose` | C15 | without a red flag, TX's status: the MRI is presumed to evaluate disc disease, and nothing is cited for that half (Q15). With a red flag, **`MET`**: another purpose. With only a doubtful flag (`doubtful`, a coded weakness without the exam result), `MET` only if TX is, else silver **`NEEDS_JUDGMENT`**: a doubtful flag is no documented condition, and the case goes to the nurse (D-021) | TX's spans; with a red flag, the flag's `SUPPORTING` spans and TX's near-misses. The clinical question isn't cited |
| `stated_deficit` | C9 | as in v0: EXAM's status, or a coded deficit (the exam result included) when the exam is silent | as in v0 |
| `none` | C13 | as in v0: silver `NEEDS_JUDGMENT` by type | none |

**Nov 1 rewrite.** On tree v1, silver dev's 200 cases give 61 approve, 70 escalate and 69 records requests. On v0 they gave 66/67/67. 68 labels changed status:
- **C6:** 30 `NOT_DOCUMENTED` → `NOT_MET` (screens naming its items), and 5 `MET` → `NEEDS_JUDGMENT` (coded weakness alone);
- **C5:** 21 `NOT_DOCUMENTED` → `NOT_MET`;
- **C2:** 6 `NOT_MET` → `NOT_DOCUMENTED`;
- **C15:** 6 labels.

**Review fixes (Nov 1, independent checkpoint review).** These changed 5 labels' status and 14 labels' evidence; the outcome mix is unchanged:
- C15 on the 5 doubtful-flag cases went `MET` → `NEEDS_JUDGMENT`;
- a bone-risk line no longer settles C4;
- a screen beside a present flag is `ENTAILED`.

## Manifests

- **One `InjectionManifest` per case.** Each leaf takes its concept's planned status as `intended_status`, and that concept's planted spans as `PlantedSpan`s, with role, injection and template ID unchanged.
- **Checks before writing:**
  - `check_manifest` passes;
  - the status rules hold: `MET` has a `SUPPORTING` span and no `REFUTING` one, and so on;
  - **a contradiction is checked for its own shape instead.** A criterion with a `CONTRADICTION` span has its `intended_status` set to the record's truth. So it needs one `SUPPORTING` and one `REFUTING` `CONTRADICTION` span, in different documents;
  - a record whose span offsets don't fit its quote is reported as malformed, not raised.
- **Output:** `data/manifests/<partition>.jsonl`.

## Silver `GoldLabel`s

- **One per (silver-pool case, leaf).** Gold-pool cases get manifests but no silver labels: their labels come from people.
- **Labeler fields:** `annotator = "silver:<prompt_version>"`. `labeled_on` is the record's `generated_on`, or `--generated-on` for records written before that field existed (validation's first 80).
- **Evidence**, by role:
  - `SUPPORTING` becomes `SUPPORTS`/`ENTAILED`;
  - `REFUTING` becomes `REFUTES`/`ENTAILED`;
  - `NEAR_MISS` becomes `SUPPORTS`/`NOT_ENTAILED`;
  - `DISTRACTOR` is dropped.

  A span repeated under one leaf is kept once. Every label passes `check_label`.
- **Status.** It is `intended_status`, unless `needs_judgment()` says `NEEDS_JUDGMENT`, or the leaf's plan is a doubtful red flag (tree v1, D-037). `NOT_MET` and `NOT_DOCUMENTED` pass through unchanged (D-002).

**`needs_judgment()` is the one switch.** It holds the derivation rule Track C approved on Oct 31 (taxonomy, "NEEDS_JUDGMENT in silver"): a planted `CONTRADICTION` span, or a leaf typed `JUDGMENT` or `UNRESOLVABLE`, gives `NEEDS_JUDGMENT`. `intended_status` stays without `NEEDS_JUDGMENT`. A later change to the rule changes this function and nothing else.

## Files

| Pools | Manifests | Silver labels |
|---|---|---|
| train, validation, dev-test | `data/manifests/<partition>.jsonl` | `data/gold/silver_dev.jsonl` (silver-pool cases only) |
| holdout | `manifests.jsonl` in the guarded holdout case directory (D-031) | the guarded silver holdout file from `policylens.config` |

- **The holdout** is written by `--partition holdout`. It refuses to run inside Claude Code, and a person runs it in their own terminal.
- **Output files** are fully rewritten, sorted by case and criterion, LF only.

## Tests

On the pipeline fixture's tree and cases, with generation records built from its gold spans:
- the silver statuses equal the fixture's gold statuses, including `NEEDS_JUDGMENT` for the contradiction;
- each role maps as above;
- a refused map for each of the four reasons;
- a broken offset fails `check_manifest`, and a status-rule break is refused;
- switching `needs_judgment()` changes only the contradiction's status;
- holdout paths are compared, never opened.
