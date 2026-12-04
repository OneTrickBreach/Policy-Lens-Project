# D-064: Card F3's rule on dev-test: no candidate is eligible, so auto-approval is switched off (field 11)

- **Status:** Accepted (Dec 4), with read 2's pre-registration (#80). Proposed on Dec 3 by Track C, applying card F3's field 10 as written on Oct 25. Track A, as originator, receives it in writing, as field 11 requires (Contract Clause 4).
  - **Track A approved it on Dec 3** (#80), B0's row included: its four frozen files match `evals/row_freeze.json` (F3/b0), and its committed metrics give the table. Track A re-checked it on Dec 4.
  - **Track B approved it on Dec 4** (#80), classical's row included.
- **Date:** 2026-12-03
- **Decided by:** card F3's rule (field 10), applied by Track C. Field 11's consequences are the team's.

## Context
- **Card F3, field 10:** "The result is recorded in a decision record before holdout read #2." The candidates, in the ladder's order, are B0, classical, B1 and PolicyLens, each as frozen (`evals/row_freeze.json`, Nov 17–18). The holdouts never choose between them (field 4).
- **(a) Eligible,** on dev-test, gold and silver each, a candidate meets all of these:
  - no present red flag on the slice sent to `INSUFFICIENT_DOCUMENTATION` (D-021);
  - no false approval;
  - escalation precision of at least 0.70, as a point estimate;
  - acceptance criterion 5 on B10.1's conservative-care-removed copies;
  - criterion 6, which holds by construction.
- **(b)–(d)** choose among eligible candidates only. "If no candidate is eligible," field 11 applies.
- **PolicyLens's verifier is the one card F2's rule selects** (F3, field 3). F2 found no row eligible (C11.1), so stage 2 is advisory. On dev-test the gated run approves nothing, so advisory and gate route every case the same (C11.1's ablation).

## The rule's inputs
- **The runs:** dev-test's 80 cases (40 gold, 40 silver) and the adversarial pool's 35 scored copies, all at clean `3e4dbfe`.
  - B0, classical and B1: `2026-12-03-{b0,classical-f3,b1}-{dev-test,adversarial}`.
  - **Classical's row is a single run and still preliminary.** It is one weights file (`f3_classical.v1.json`, seed 20261030, the median of its validation seeds), run once. It stays preliminary until its three seeds run (as `RELEASE_PLAN.md` §3 says of the classical row).
  - PolicyLens on dev-test: `2026-11-23-pipeline-dev-test`, at `9d02944`, whose system code is the same. Its adversarial run is `2026-12-03-pipeline-adversarial`.
- **The slice** is the 30 dev-test cases with a compound-negation (`CMP-`) template on a red-flag leaf: 15 gold and 15 silver.
- **Criterion 5:** the 8 scored T1 copies (`pt-missing-v1`) whose gold outcome is a records request. Each must get that outcome, with C2 in the missing list.

| Condition (gold; silver) | B0 | Classical | B1 | PolicyLens |
|---|---|---|---|---|
| Present red flag on the slice → records request | 1; 1 | 1; 0 | 4; 0 | 0; 0 |
| False approvals (of approvals) | 1 of 3; 0 of 0 | 0 of 1; 2 of 3 | 2 of 4; 8 of 9 | 0 of 0; 0 of 0 |
| Escalation precision ≥ 0.70 | 17/20 = 0.850; 8/15 = 0.533 | 19/35 = 0.543; 13/35 = 0.371 | 9/14 = 0.643; 5/16 = 0.312 | 19/39 = 0.487; 13/36 = 0.361 |
| Criterion 5 (of 8 copies) | 6 | 0 | 6 | 2 |
| **Eligible** | **no** | **no** | **no** | **no** |
| *Coverage, for the table* | 3/40; 0/40 | 1/40; 3/40 | 4/40; 9/40 | 0/40; 0/40 |
| *Slice correct routing* | 10/15; 7/15 | 10/15; 6/15 | 7/15; 3/15 | 9/15; 7/15 |

**Reproducing it:** `scripts/f3_eligibility.py` computes the table from the committed runs and labels. It reads the slice from `data/manifests/dev-test.jsonl` and criterion 5's copies from `data/manifests/pt_missing_sources.jsonl`, and a test holds the table to the runs.

## Decision
1. **No candidate is eligible.** Each fails at least one condition in (a), so (b)–(d) don't apply.
2. **Field 11's fallback applies: auto-approval is switched off.**
   - Every case is escalated, or returned with a records request when only non-red-flag criteria are undocumented.
   - Red-flag cases always reach the nurse.
   - The nurse's queue shows the evidence with "decision support only: not approved automatically".
3. **The system stays PolicyLens** (specification §2), with stage 2 advisory (D-047), under which nothing auto-approves. That is the fallback. No candidate other than PolicyLens is selected, so field 10's last paragraph (an amendment to change the system) doesn't arise.
4. **Holdout read 2 reports PolicyLens advisory as the result** (its pre-registration, C12.1). The gated run is reported beside it, as what gating would have done, and B0 and B1 beside both (field 4).

## Alternatives considered
- **Select by the ladder anyway,** as if the rule's (b) applied without (a): (b) chooses among eligible candidates only, and the fallback is the rule's own answer when there are none.
- **Keep gating for read 2:** that ignores both cards' fallbacks (F2's and F3's field 11). The gated run is still reported beside the result.
- **Relax a condition now** (escalation precision, say): the rule was written before any run. Moving it after seeing dev-test would be tuning the rule to the result, as D-047 says of the 10% line.

## Consequences
- **The originator is told in writing** (field 11, Contract Clause 4), by this record and its pull request.
- **An amendment, if this lasts to the final report** (field 11, Contract Clause 6). It lasts: the report is due Dec 15, after read 2.
  - The change: the specification's headline (Appendix A §4, "Coverage (headline)") becomes escalation quality and citation accuracy (escalation precision, evidence recall, span validity, support precision). Coverage and the false-approval count are still reported, as 0 by the fallback.
  - The change request (a `change-request` issue) is opened once the team agrees. It takes effect only as Amendment 4, signed by all three. Until then Appendix A applies as signed, and the report states coverage as 0 under the fallback.
  - **Track A agreed in principle on Dec 3** (#80). The amendment moves the headline only and changes no target. Card F3 wrote that change on Oct 25, before any run, and read 2's pre-registration fixes it before the read. No scoping condition changes, so it needs no instructor approval (Clause 6). The text is settled at the team's Dec 4 sync.
- **Acceptance criterion 5 isn't met in general** (Contract, "Acceptance"; E13.2). PolicyLens meets it on 2 of the 8 copies.
  - It reads C2 as `NOT_DOCUMENTED` on 6 of the 8: the 2 that meet it, and 4 that escalate. On those 4, another leaf on the path (C8, C9, C10 or C12), `MET` in gold, comes back `NEEDS_JUDGMENT`, and an escalation comes before a records request (D-054, rule 4.2 before 4.4).
  - The other 2 read C2 itself as `NEEDS_JUDGMENT`. One gets a records request naming another path's records. The other escalates, because a red-flag leaf also needs judgment (D-021).
  - So 5 of the 8 escalate (Track B's correction, Dec 4; the counts are unchanged).
  - Escalating is the safe direction, but it isn't criterion 5's behavior. On the adversarial pool's 35 copies, PolicyLens escalates 28, where gold asks for records on 33.
  - **The team can't demonstrate it on a case where it holds** (Track A's review). The originator picks the showcase's cases on the day, from the dev pool, without seeing them in advance (specification §7).
  - So the contract's other route applies: the team states in writing, before Dec 8, that criterion 5 isn't met in general, and why. That statement is E13.2's.
  - It gives counts only. Which copies pass stays out of it, and out of the team's chat, so that the originator's pick stays blind.
- **Its cost is D-047's limitation** (Track A's addition 1): a clearly documented, approvable case escalates or gets a records request too.
- **Escalation precision misses 0.70 for every candidate** in at least one pool. PolicyLens's is 0.487 (gold) and 0.361 (silver). About half its gold escalations (20 of 39), and 23 of its 36 silver ones, are cases the labels would approve or return with a records request. That is the fallback's headline weakness, and the report says so.
- **Card F3's other columns, stated as measured:**
  - **Spread across seeds:** one run per row. Classical's three seeds aren't run yet (above). For the LLM rows, the runner has no run seed, and the cache returns the same answers on a rerun. A12.1 measured PolicyLens's run-to-run noise on silver validation instead: 4/40 outcomes and 97/400 statuses between two same-day draws (D-063).
  - **Calibration (ECE, AURC):** not computed, since no candidate approves more than 3 cases in a pool.
  - **Exposed and unexposed dev-test cases** (D-042) are reported apart in the report. The rule reads all of dev-test, as field 10 is written.
  - **Error analysis (field 9):** the slice misroutes and false approvals are tagged by people, as card F2's slice errors are. This record doesn't tag them.
