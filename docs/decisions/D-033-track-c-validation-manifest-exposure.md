# D-033: Track C read the validation concept manifests while tuning B0; it is disclosed, and its labels on validation are flagged

- **Status:** Accepted
- **Date:** 2026-10-31
- **Decided by:** Track B (data steward), on Track C's disclosure

## Context
- **What was read.** While tuning B0's rules v0 on the validation partition (C6.2), Track C's Claude Code session read the validation concept manifests (`data/manifests/concept/validation.jsonl`).
  - They hold every validation case's planned status per concept, and its planted spans with their roles and injections.
  - They cover the gold-pool cases too, so that includes the 30 shared gold validation cases (labeling guide §7).
- **Where it shows.** Content drawn from them reached B0's rule notes in `5bdb2a8`. It was removed in `466609a`, merged as `dc98a3e`, all on Oct 31. The earlier commit stays in history.
- **Who is unblinded.** Track C's gold labeler, on validation cases only. Labeling guide §2 asks labelers never to open `data/manifests/`. Train and dev-test manifests weren't read, and no holdout file was involved.
- **No gold labels exist yet** (B7.3 hasn't started), so no label was made with this knowledge in front of anyone.

## Decision
- **Disclose; don't re-draw.** Validation isn't re-drawn and no gold case is swapped. A swap would move cases after reading, which is what D-028 avoided too. The 30 shared cases stay as they are.
- **Track C still labels the shared 30.** Three-way κ needs all three. Their labels are flagged wherever they are used:
  - **The B7.2 agreement report** runs with `--unblinded <Track C's handle>`. It marks every pair with that handle and reports κ over the blind pair beside the three-pair mean. Each status disagreement or span difference involving that handle is marked, as is a span difference whose `used` annotator is that handle (`docs/specs/labels-agreement.md`).
  - **The datasheet (B12.1)** states the exposure in its disclosures (`docs/datasheet.md`).
- **The κ threshold** (0.70, PLAN.md §9.5) is judged on the blind pair as well as the mean. If the two disagree about a criterion, the team decides, and the report gives both.

## Alternatives considered
- **Drop Track C from the shared set:** keeps κ blind, but leaves one pair. That is a weaker agreement estimate than three pairs with one flagged.
- **Swap in 30 fresh validation gold cases:** there are no spare gold validation cases. Moving cases between partitions after reading breaks PLAN.md §9.4, as in D-028.

## Consequences
- **Open for the team (B7.3 batches):** the 30 single-labeled gold cases are dealt round-robin. About 3 of their 10 validation cases would go to Track C, labeled by one unblinded person. Track B proposes dealing the validation single cases to the two blind labelers only, with Track C taking dev-test cases. That needs the team's OK before `labeling_batches.v1.json` is written.
  - *Resolved Oct 31:* Track C asked for this dealing. The plan was written with `--unblinded` for Track C's handle: Track C labels 10 dev-test singles, and the two blind labelers 5 validation and 5 dev-test each.
- **Evaluation spans.** `eval/derive.py` uses the spans of the handle that sorts first (`docs/specs/eval.md`). If that is Track C's handle, the shared cases' evaluation spans come from the unblinded labeler. Flagged to Track C, who owns `derive.py`.
- **B0 on validation** is tuned with knowledge of validation's plan. Its validation numbers are tuning numbers only. Its reported numbers come from dev-test and the holdout, which it hasn't seen.
- **Read #1 pre-registration** notes this alongside D-028.
