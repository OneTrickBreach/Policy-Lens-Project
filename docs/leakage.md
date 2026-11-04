# Leakage: where test information could reach training or tuning, and what stops it

Each row names a way information from the data we score on could reach what we build or tune, the guard against it, and where to check the guard. The disclosures, events that did happen, are in [`datasheet.md`](datasheet.md), "Disclosures". This page is the map.

## The partitions, and what each may be used for

| Partition | Cases | Used for | Scored when |
|---|---|---|---|
| train | 120 silver | tuning, and C10.3's verifier training data | any time |
| validation | 40 gold, 40 silver | tuning: rules, prompts, thresholds, the stage-2 check (C9.3) | any time; **its numbers are tuning numbers, so they are optimistic** |
| dev-test | 40 gold, 40 silver | the experiment cards' comparison | only after every row is frozen (`evals/row_freeze.json`) |
| holdout | 40 gold, 200 silver | the reported numbers | twice, by a person, at the pre-registered reads (D-008) |

The baseline numbers in `evals/results/` are on validation. **B0's rules were revised on validation** (v0, v1, v2), and so were the pipeline's prompt and retrieval. Those numbers show the systems work, and how they compare. The unbiased numbers come from dev-test and the holdout.

## The risks

| Risk | What stops it | Where to check |
|---|---|---|
| **A patient in two partitions** | The split is patient-level: one case per patient, seeded and assigned at generation, before anyone reads a case (`data/splits.py`, `assign`). A rejected case's slot goes to the same partition's next spare, never another partition's patient | `data/splits/assignment.v1.json`; `tests/data/test_splits.py`; `scripts/reproduce.py` checks every smoke-subset case against it |
| **Reading the holdout outside a scheduled read** | Holdout files stay uncommitted until the freeze, then only behind the guard (D-031). Repository hooks block automated tools, AI coding assistants included, from reading or writing them. `.ignore` hides them from search, and `.gitattributes` keeps diffs from printing them. The runner refuses holdout paths (`eval/runner.py`, `refuse_holdout`). Only the read loader opens them: run by a person, after a merged pre-registration, on a clean tree, with every file's hash checked and every open logged (`eval/holdout.py`) | `docs/specs/hooks.md`; `tests/hooks/test_guard_holdout.py`; `tests/eval/test_holdout.py`; `evals/holdout_reads.log` (written at the first read) |
| **Tuning on the scoring data** | Validation is the tuning set. Dev-test is scored only once every row is frozen, and each row's frozen files are leak-checked against the dev-test charts its owner saw (`labels/exposure.py`). The holdout is read twice, with the claims pre-registered first (`evals/preregistration/`) | `evals/row_freeze.json`; `docs/specs/dev-test-exposure.md`; D-042 |
| **Phrasing shared across partitions** (a system learning the generator's wording) | Each partition has its own near-miss templates (catalog v1, B8.2). The imaging order's code-written lines come in two wording banks, one for tuning partitions and one for scoring partitions (D-034). The holdout's quotes were checked against dev sentences: no exact duplicate, 3 close matches, left uninspected (`docs/specs/template-disjointness.md`) | `tests/data/test_template_disjointness.py`; datasheet rows of Oct 31 and Nov 1 |
| **Labels that encode the generator** | Silver labels come from the same generation records as the text, so silver numbers can flatter a system that learns the generator. Gold labels are by people, from the chart and the rubric, and the two are always reported apart. The verifier (C10.3) trains on train silver only and is validated on gold | `labels/silver.py`; PLAN.md §9; the results' separate gold and silver pools |
| **A baseline tuned with the answers in view** | While tuning B0's rules on validation, Track C's session read validation's concept manifests: the planned statuses and planted spans that silver labels are written from (D-033). B0's silver-validation numbers are disclosed as tuning numbers. B0 is scored without that exposure only on dev-test (after the row freeze) and the holdout | D-033; the datasheet's Oct 31 row; `evals/results/README.md` |
| **Labelers who saw the answers** | Track C's labeler read the validation manifests while tuning B0 (D-033), so those labels are flagged unblinded, and a blind labeler's label is used first. Holdout red-flag membership was visible for a day through PR #1 (D-028); no system read it. Gold labelers know the template catalog exists | `eval/derive.py`, `resolve(unblinded=...)`; D-028; D-033; the datasheet |
| **The reader being the writer** | The model that writes the notes (Gemma) and the models that read them come from different families (D-010, D-017) | `policylens/llm/models.py` |
| **Preprocessing fitted across cases** | Nothing is fitted across cases. BM25 and the embeddings index one case at a time. B0's rules are written by hand. The local models are pinned and used as downloaded | `retrieval/`; `data/data_version.json` (`external.local_models`) |
| **Duplicate cases** | Case IDs are derived from patient IDs. The runner refuses a case ID that appears twice | `eval/runner.py`, `load` |
