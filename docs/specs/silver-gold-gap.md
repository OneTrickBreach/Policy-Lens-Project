# Silver–gold gap (B10.2)

**Status (Nov 15):** The comparison and its command are built and tested on the pipeline fixture only (`policylens/labels/gap.py`, `tests/labels/test_gap.py`). The command hasn't run on real labels: each part waits for the round-2b seals below. Track C settled storage, timing and reporting on Nov 15.

Silver labels record what the generator meant; gold labels record what people read (experiment cards, "By label"; card F2's datasheet gap). B10.2 measures how far apart they are on the same cases.

## Which cases

No case has both labels as committed: silver labels exist only for silver-pool cases, and gold only for gold-pool ones. `silver_for` derives silver labels for gold-pool (and adversarial) cases by the same rules, from their generation records, with no model call. They are written to **`data/gap/`** only. No training or scored run reads that folder, and they never join `silver_dev.jsonl` (Track C, Nov 15).

Three parts, each reported on its own:

| Part | Cases | Runs only after (Track C, Nov 15) |
|---|---|---|
| `validation` | the 40 gold validation cases, settled | the person running it has sealed their own round-2b batch, complete |
| `dev-test` | the gold dev-test cases | all three round-2b batches are sealed, collected (`data/gold/labels/round2b/`) and merged into `data/gold/dev.jsonl` |
| `adversarial` | the B10.1 copies, once a person has confirmed their gold labels (`data/gold/adversarial_dev.jsonl`), less the copies the scored pool drops (`adversarial_pool.dropped()`, Nov 21), which the report names under `left_out` | the same as dev-test, since the copies are dev-test cases; and their gold file exists |

The timing keeps labelers blind: nobody sees silver's reading of a case they still have to label. `validation` reports each status figure twice, with and without the labels of the annotator who saw the validation manifests (D-033). The other parts don't, because D-033 covers validation only.

## The command

```bash
uv run python -m policylens.labels.gap --part validation --annotator <handle> \
    --tree data/criteria/criteria_tree.v1.json --concept-map data/manifests/concept_map.v1.json \
    --red-flags data/criteria/red_flags.v1.json --generated-on 2026-10-30
uv run python -m policylens.labels.gap --part dev-test --annotator <handle> ...   # same flags
```

- **It checks the seals first** (`require_seals`), before it reads any case or label. It refuses with the reason, and writes nothing:
  - **for `validation`:** the round-2b sealed file of `--annotator` (`.cache/labeling/sealed/round2b/<handle>.jsonl`) must exist and hold that person's whole batch, shared and single cases;
  - **for `dev-test` and `adversarial`:** every round-2b annotator's collected file must exist and be complete, and every label in it must be in `data/gold/dev.jsonl`. Your own seal isn't enough.
  - **The merged check assumes a round-2b settle adds the team's labels beside the sealed ones,** as Part A's did, and leaves each annotator's own label in `dev.jsonl`. A settle that replaced them would make this check refuse.
- **Every input path is checked first.** `--tree`, `--concept-map` and `--red-flags` go through `refuse_holdout` before anything opens them (D-008).
- **`--generated-on`** is the fallback date for generation records without one. Validation's 80 records predate the field, as for dev silver.
- **Outputs:**
  - `data/gap/<part>.silver.jsonl`: the derived silver labels, sorted;
  - `data/gap/<part>.report.json`: the report, with the commit it ran at and whether the tree was clean. Untracked files count as unclean, as `runner._dirty` counts them.

  An unclean run says so and isn't a result. The command prints counts only.
- **`validation.report.json` stays unshared until all three round-2b seals are in** (Track C, Nov 15). It lists every disagreeing unit, and a labeler who hasn't sealed shouldn't see silver's reading set against gold. The validation part runs after one person's seal, so the report is neither committed nor shared before then. Its printed counts may be shared.
- **When the outputs are committed,** the data version is rewritten in the same change. `data/gap/` has its line in `data_version.py`'s sources (Track C's file, Nov 22), and a test holds every committed data file to a listed source.

## What `compare` reports

The gold label is the resolved one (`derive.resolve`). A `JUDGMENT` or `UNRESOLVABLE` leaf counts as `NEEDS_JUDGMENT` on both sides, as `derive.py` reads gold. Every proportion carries a Wilson 95% interval.

- **Status, per leaf and overall:** agreement, Cohen's κ (`agreement.cohen_kappa`), and the full table of gold status against silver status. `NOT_MET` against `NOT_DOCUMENTED` is counted on its own (D-002). Each disagreeing unit is listed by case ID, leaf and the two statuses.
- **Outcome, per case:** the outcome each derives (`decide.status_outcome`), their agreement and table, and two counts:
  - of the cases silver approves, those gold doesn't. This shows how far a bound reported on silver can be trusted (D-045);
  - of the cases gold approves, those silver doesn't.
- **Evidence, per leaf and overall**, matched as `evidence_recall` matches:
  - gold's `ENTAILED` spans that silver cites with either stance;
  - silver's `ENTAILED` spans that gold confirms with the same stance;
  - the support labels on spans both cite with the same stance, as a table. This is card F2's "silver–gold disagreement on slice pairs".
- **Per difficulty type:** status agreement for each type the generator planted on the leaf (`kinds`): each injection, `COMPOUND_NEGATION` (a `CMP-` template), `NOT_DOCUMENTED`, or `PLAIN`. Also the number of cases with a hard injection. The types come from the manifest, which is silver's reading, so `NOT_DOCUMENTED` there means "silver reads it so", not "gold does".

The report holds IDs, statuses and counts, never case text.

**Groups are small.** About 10 labels per case, and fewer per type, so the report gives counts and intervals and no significance tests.

## Where the numbers go (Track C, Nov 15)

- **The outcome-level gap** goes into read 2's pre-registration, as a dev number fixed before the read. That covers outcome agreement, and the cases silver approves that gold doesn't, from the validation and dev-test parts.
- **The criterion-level gap** (status, evidence and difficulty type) goes in the report.
- **The validation part isn't fully independent** (Nov 19). On validation, the settled gold labels (mostly settled Nov 9) and the fixed silver rules (Nov 12, B9.2) both follow Track A's Nov 9 rulings, so the two sides share those rulings, and validation's gap may understate the true one. The dev-test part, labeled in round 2b after the rules were fixed, is the out-of-sample measure. The report says so beside the validation figures.

## Known: C2 on vague-duration cases

Rubric v1's C2 (D-040, Q2) needs one quote showing both the care and the persisting symptoms. Where the notes hold only a vague-duration near-miss beside the rendered care record, silver reads C2 `NOT_DOCUMENTED` although the generator planned it as met. That is 30 of the 200 dev C2 silver labels (train 18, validation 5, dev-test 7). The same pattern appears in 12 gold-pool generation records (validation 7, dev-test 5), which this comparison covers. The question is with Track A (Nov 15). The gap shows whether gold labelers read those cases the same way.
