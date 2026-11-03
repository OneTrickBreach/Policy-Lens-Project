# Card F1's baseline: rule-based transcription (F1/rules, Track C)

Card F1, field 3. The code is `policylens/criteria/rules_draft.py`; the cue lists are `policylens/criteria/rules/f1_rules.json`.

## What it does

- **One leaf per policy sentence that states a coverage condition.** A sentence qualifies when it has a condition cue ("must", "is required", "may be allowed", "providing", …) and no billing, coding, enrollment or contractor-process cue.
- **Types, in order.** Judgment words first ("reasonable", "considered", "will affect", "needed to", …) make it JUDGMENT; then durations and dates make it TEMPORAL; anything else is OBJECTIVE. It never writes UNRESOLVABLE.
- **The claim** quotes the clause whole into one template, so it can't narrow or broaden it.
- **An OR wherever the policy lists alternatives:** a lead-in line ending in a colon, over the lines it introduces; and a sentence opening "However," over the rule before it.
- **A sentence opening "The X"** continues the condition just before it, when that condition names X: one requirement told in two sentences.

## Its inputs

- **The policy text:** the pinned LCD L34220 v40, parsed with offsets (A6.1).
  - The page is git-ignored. This machine fetched a fresh copy on Nov 3, whose page hash differs from the pin, but its policy text is the frozen tree's (`policy:L34220-v40:f1e697369cd1`). Stage 1 accepts every tree v1 clause on it, so per D-038 the pin stands.
  - `policy_document()` uses the pinned page when it is present, and otherwise that local copy, only if its policy text matches.
- **Validation:** the Associated Information section, the same text Track A's drafter tunes on (`criteria/extract.py`). It holds five of tree v1's leaves: C8, C9, C10, C12 and C13.
- **Test:** the coverage section, scored once (C2, C4, C5, C6 and C15).

## Trials (validation only; the card allows 12)

The score is card F1's faithful-leaf rate, automatic part: a draft leaf whose clause overlaps the reference's by at least 0.5, with the same type. Claim scope is the judges' (field 5).

| Trial | Rules | Clause and type | Dangerous typing | Spurious leaves | Change for the next |
|---|---|---|---|---|---|
| 1 | `f1-rules-v0`, from the taxonomy's definitions and field 3 | 5/5 | 0 | 2 | C8's second sentence ("The order must …") stood alone; a contractor-process sentence matched "reasonable and necessary" |
| 2 | `f1-rules-v1`: continuation of "The X"; exclude a sentence whose subject is the contractor | 5/5 | 0 | 0 | none: frozen |

## The full draft (once, Nov 3, after the freeze)

- `data/criteria/drafts/rules.f1-rules-v1.json` is a schema-valid tree that stage 1 accepts: 12 leaves (10 OBJECTIVE, 2 JUDGMENT) and 2 OR groups.
- It is scored by the two judges with the other rows (card F1, field 5), in shuffled, anonymized drafts. Nothing in it was read to change the rules.
- PLAN.md §3 asks for 8–10 leaves, so its extra leaves count as spurious. That is the baseline's known weakness: it drafts a leaf for every condition sentence.

## The row freeze

F1/rules is frozen in `evals/row_freeze.json` with both files. Track B's leak check (`policylens/labels/exposure.py`) found no exposed-only phrase in them (Nov 3).
