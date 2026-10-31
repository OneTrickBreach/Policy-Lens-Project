# Silver labels (B7.1)

`policylens/labels/silver.py` turns the generator's concept-level records (`data/manifests/concept/<partition>.jsonl`, B6.3) into per-leaf `InjectionManifest`s and silver `GoldLabel`s. The rules are the ones in `docs/difficulty-taxonomy.md`, "Silver labels". Nothing here calls a model or looks at a case's text beyond checking spans.

```bash
uv run python -m policylens.labels.silver --tree data/criteria/criteria_tree.v0.json \
    --concept-map data/manifests/concept_map.v0.json [--generated-on 2026-10-30]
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
- **Splitting a concept by the record's facts** (one leaf per red flag, say) isn't supported in v0. If tree v0 needs it, the map format gains it then, with a test.
- **Written by Track B** when the tree lands, and reviewed by Track A.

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
- **Status.** It is `intended_status`, unless `needs_judgment()` says `NEEDS_JUDGMENT`. `NOT_MET` and `NOT_DOCUMENTED` pass through unchanged (D-002).

**`needs_judgment()` is the one switch.** The rule is still open with Track C (taxonomy, "NEEDS_JUDGMENT in silver"). Until they answer, the derivation rule stands: a planted `CONTRADICTION` span, or a leaf typed `JUDGMENT` or `UNRESOLVABLE`, gives `NEEDS_JUDGMENT`. If Track C instead adds `NEEDS_JUDGMENT` to `intended_status`, this function changes and nothing else does.

## Files

| Pools | Manifests | Silver labels |
|---|---|---|
| train, validation, dev-test | `data/manifests/<partition>.jsonl` | `data/gold/silver_dev.jsonl` (silver-pool cases only) |
| holdout | `manifests.jsonl` in the guarded holdout case directory (D-029) | the guarded silver holdout file from `policylens.config` |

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
