# D-047: Stage 2 is advisory: it disagrees with gold support labels on over 40% of spans

- **Status:** Accepted (Nov 3), by C9.3's rule. Track A, who asked for C9.3, confirmed it as originator on Nov 4, citing the specification's F2: over 10% disagreement and stage 2 "becomes advisory: it can force an escalation, never an approval." Track A added two conditions, recorded below ("Track A's additions"). The rate is re-measured on settled gold, and the result is added here.
- **Re-measured on settled gold (Nov 14):** the pinned model disagrees on 282/644 = 0.438 [0.400, 0.476] (`evals/results/2026-11-15-stage2-validation-gold-settled/`), so it stays advisory. C10.3's fine-tuned verifier passes, at 0.079; its gating record is D-056.
- **Advisory mode ended Nov 17:** Track A accepted D-056, so stage 2 gates with C10.3's verifier. The pinned model's 0.438 still stands: this record holds for it.
- **Date:** 2026-11-03
- **Decided by:** Track C, applying PLAN's rule (C9.3; §16, "Stage 2 unreliable")

## Context
- **The rule.** D-009: stage 2 must be validated against gold support labels before it gates approval. C9.3: if it disagrees with them on more than 10% of spans, it becomes advisory. "It can force escalation, never approve." The check runs on gold dev before holdout read #1.
- **The measurement** (`policylens/eval/stage2.py`, `scripts/validate_stage2.py`). Stage 2, exactly as the pipeline runs it (`support-v1`, context width 0), judged every gold span, and its verdict was compared with the person's support label. The headline counts spans on leaves stage 2 can gate; JUDGMENT and UNRESOLVABLE leaves are reported apart. Validation only: dev-test isn't scored before the row freeze (D-042).

| | Gold validation (round 1, provisional) | Silver validation |
|---|---|---|
| Spans | 620 | 518 |
| Disagreement | 266/620 = 0.429 [0.391, 0.468] | 288/518 = 0.556 [0.513, 0.598] |
| False acceptance (person rejected, stage 2 accepted) | 19/163 = 0.117 [0.076, 0.175] | 5/48 = 0.104 [0.045, 0.222] |
| False rejection (person accepted, stage 2 rejected) | 247/457 = 0.540 [0.495, 0.586] | 283/470 = 0.602 [0.557, 0.645] |
| Disagreement on SUPPORTS / REFUTES spans | 0.534 / 0.203 | 0.752 / 0.213 |
| Onset check (D-043) | 11 spans, none disagree | 14 spans, none disagree |

- Results: `evals/results/2026-11-03-stage2-validation-gold-round1/` and `…-silver/`.
- **The settle can't bring it under 10%.** Both intervals lie wholly above the line. The gold settle adjudicates 28 (case, criterion) labels on validation. Even if every span in them moved stage 2's way, disagreement would stay far above 10%.
- **Both directions fail.**
  - Stage 2 rejects about half the spans people accept. That is F-002's terse record lines, at scale.
  - It also accepts about one in nine spans people reject, which is the direction that would approve wrongly.

## Decision
- **Stage 2 is advisory** (`pipeline.py`, `STAGE2_MODE = "advisory"`, `pipeline-v3`):
  - a case that would auto-approve goes to a nurse (`ESCALATE`) instead;
  - stage 2's rejections still send cases to a nurse, as before;
  - every criterion status, citation and verdict is unchanged and shown, and the provenance records `stage2_mode`.
- **What "advisory" means.** Stage 2 has two powers when it gates:
  - its acceptance is required for approval;
  - its rejection sends the leaf to a nurse.

  "It can force escalation, never approve" keeps the second power and drops the first. Without stage 2's acceptance nothing has validated the evidence, so nothing auto-approves. Letting stage 1 alone approve, with stage 2 as a veto, would be the same gate as before, because a span stage 2 doesn't veto is one it accepted.
- **The way back to gating.** A verifier that passes C9.3 on settled gold validation (disagreement at most 10%) gates approval again, with its own record, and `STAGE2_MODE` returns to `"gate"`. The candidates are C10.3's fine-tuned DeBERTa and card F2's others; F2's comparison (C11.1) measures them all.

### Track A's additions (originator, Nov 4)
1. **A limitation to list.** While stage 2 is advisory, a case with a clearly documented red flag escalates too, as every case does, and card F3 needs every span through both stages. So F3's PolicyLens row and the final report list that as a limitation.
2. **When gating may return.** Only for a verifier that passes C9.3 on settled gold dev, never on the holdout. It needs a record of its own, and that record merges before read 2's pre-registration does.

## Alternatives considered
- **Wait for the settle:** the intervals already exclude 10%, and read #1 is due Nov 10. Waiting changes nothing but the date.
- **Lower the bar to the measured rate:** the 10% rule is the originator's, written before any number was seen. Moving it after seeing one would be tuning the rule to the result.
- **Use stage 2 as a veto only:** under it stage 2 still gates approval, as explained above, so it would ignore the rule.

## Consequences
- **PolicyLens auto-approves nothing until a verifier passes C9.3.**
  - Its coverage is 0 and its false approvals are 0 by construction.
  - It already approved nothing on silver validation (pipeline-v2, Nov 3), so no dev result changes in outcome.
  - Card F3's PolicyLens row is reported with that, and with Track A's limitation (addition 1).
- **Read #1 is unaffected.** It measures citations and support precision, and those verdicts don't change.
- **Read #2** reports whichever mode the system is in on Dec 1.
- **C10.3 and F2's comparison now decide whether PolicyLens approves at all,** so they come first in Week 10.
- **No contract change.** The contract says a result that misses a target is reported, not dropped. The 5% false-approval bound (D-045) is met trivially while nothing approves, and is reported as such.
