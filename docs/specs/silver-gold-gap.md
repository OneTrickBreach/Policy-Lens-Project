# Silver–gold gap (B10.2)

**Status (Nov 15):** The comparison is built and tested on the pipeline fixture only (`policylens/labels/gap.py`, `tests/labels/test_gap.py`). It hasn't run on real labels. Its command, and where the silver labels for gold cases are kept, wait on Track C (below).

Silver labels record what the generator meant; gold labels record what people read (experiment cards, "By label"; card F2's datasheet gap). B10.2 measures how far apart they are on the same cases.

## Which cases

No case has both labels as committed: silver labels exist only for silver-pool cases, and gold only for gold-pool ones. `silver_for` derives silver labels for gold-pool (and adversarial) cases by the same rules, from their generation records, with no model call. They are for the comparison only and never join `silver_dev.jsonl`, so no system trains on or is scored against them.

Three groups, each reported on its own:
1. **Validation gold** (40 cases, settled), with and without the labels of the annotator who saw the validation manifests (D-033).
2. **Dev-test gold** (40 cases), once round 2b is labeled and settled.
3. **The adversarial copies** (B10.1), once a person has confirmed their gold labels.

**When.** A group is compared only after its gold labels are sealed, so no labeler sees silver's reading of a case they still have to label. Silver comes from the rules on main after the B9.2 fix (PR #40); the command is to record the commit it ran at.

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

## Open (Track C)

- Whether silver labels may be derived for gold dev cases, where they are kept, and whether the validation group may run before round 2b is sealed. The default is no.
- Whether the outcome result goes into read 2's pre-registration.
