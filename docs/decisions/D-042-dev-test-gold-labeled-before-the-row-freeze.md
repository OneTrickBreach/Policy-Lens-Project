# D-042: Round 1 labeled 20 dev-test gold cases before any row was frozen; it is disclosed, checked at the freeze, and no more dev-test is labeled until then

- **Status:** Accepted (Nov 3)
- **Date:** 2026-11-02
- **Decided by:** Track B (data steward), with the team's OK on Nov 2. Track C and Track A agreed on Nov 3.

## Context
- **The rule.** The experiment cards (§2.2, "By people") say each row owner freezes their rules, features and prompts before labeling any dev-test case. Dev-test is opened only after every configuration is frozen (the partition table; PLAN.md §9.5).
- **What happened.** The round-1 batch plan (`labeling_batches.v1.json`, Oct 31) dealt 20 of the 40 dev-test gold cases as singles. All three labelers own unfrozen rows:
  - Track B: the classical rows on F1–F3; 5 dev-test charts.
  - Track A: the baselines; 5 dev-test charts.
  - Track C: B1, the pipeline and the deep rows; 10 dev-test charts.
  
  They were labeled on Nov 1–2. Nobody flagged the clash when D-033 moved Track C's singles onto dev-test.
- **What was exposed:** each of those 20 charts' text, read by one person.
- **What was not exposed:** dev-test manifests, another person's labels, and any score or error. No pipeline or baseline ran on dev-test.
- **The risk:** a rule, word list, prompt or few-shot example picking up a phrasing seen only in those charts. The template banks make such a leak findable. Dev-test's near-miss templates and order wordings (bank B, D-034) occur in no train or validation chart.

## Decision
- **Disclose; don't re-draw.** The 20 cases stay gold and keep their labels. Re-drawing after reading is what D-028 and D-033 avoided.
- **No more dev-test labeling until every row is frozen.** Round 2 is split into two parts:
  - **2a** relabels C2, C10 and C15 on the shared 30 and the validation singles, once D-040 merges;
  - **2b**, after the row freeze, relabels the dev-test singles on those leaves and labels the 20 unused dev-test gold cases in full, 15 of them by all three for a clean κ.
  
  2b's export refuses until the row freeze record (`evals/row_freeze.json`, Track C's `policylens/eval/row_freeze.py`) is complete: all 11 card rows frozen, and no frozen file changed since (`docs/specs/labels-batches.md`).
- **A leak check at the freeze** (`policylens/labels/exposure.py`, `docs/specs/dev-test-exposure.md`).
  - It finds every 5-word phrase that occurs in the 20 exposed charts and in no train or validation chart, nor in the tree, its source or the rubric.
  - It lists every place a row's frozen rules, word lists, prompts or examples hold one. It reports places only, never the phrase.
  - A person from another track reads each hit and judges it. A hit that is a leak is removed and the row re-frozen before dev-test is scored.
  - The Nov 2 baseline is clean: no phrase in `policylens/` outside the generator and the labeling tools.
- **A sensitivity split in Week 9:** each row's dev-test results on the 20 exposed cases and on the 20 unexposed ones, and on the cases its own owner read.

## Alternatives considered
- **Swap the 20 for unread cases:** there are no spare dev-test gold cases, and moving cases after reading breaks PLAN.md §9.4.
- **Leave dev-test gold to the freeze and drop the 20 labels:** it loses half of dev-test gold. It also can't un-read the charts, so the exposure stays either way.
- **Skip fresh cases and report the relabel κ with a caveat:** that leaves no κ for D-040 that the team's discussion didn't see. Labeling the 20 unused cases after the freeze costs little, because they have to be labeled for dev-test gold anyway.

## Consequences
- **Datasheet:** a disclosure row (`docs/datasheet.md`). Read #1 pre-registration notes it beside D-028 and D-033.
- **PLAN.md** says when dev-test gold is labeled (§9.5 step 4), and that after the row freeze a leaf still below 0.70 is reported as a limitation (§9.5 step 3, B7.2 and the risk table).
- **Round 2b's κ** arrives after the freeze. If a leaf is still below 0.70 on the 15, it is reported as a limitation, not rewritten: a rubric change then would change silver, which is training data.
  - **This needs a signed amendment first** (Track A, Nov 4). The specification's scoping condition 3 says a labeling disagreement "means the rubric is underspecified, so the team fixes it and relabels", and reporting a leaf as a limitation instead changes Appendix A. Track A folds it into the 120-gold amendment. Until that is signed, the PLAN lines above don't apply. It first matters at round 2b's κ, after Nov 17.
- **What round 2b's labelers know about dev-test** (Track A, Nov 4). The datasheet and the silver spec say no dev-test order carries a question that only characterizes an established diagnosis (both such wordings are in bank A). So round 2b's labelers know that while they label dev-test. It's probably harmless, since labels are read from the chart, but it's an exposure: they know one wording a dev-test order can't have.
- **The row freeze record** is Track C's `evals/row_freeze.json` (Nov 3), and 2b's gate reads `row_freeze.complete()`. Every row owner runs the leak check on their frozen files before dev-test is scored.
