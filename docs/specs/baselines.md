# Baselines (C6.2, C7.1)

What PolicyLens is measured against (PLAN.md §11.1). Both produce schema-valid `Decision`s through the same tree walk as the full system (`policylens/decide/`, version 0), so the outcome metrics compare like with like. Their verdicts are their own, under a `baseline:` verifier ID (D-025).

## B0: keyword and rule matcher (`baselines/b0_keywords.py`)

No AI and no retrieval. For each leaf, a **rule**:

| Field | Meaning |
|---|---|
| `supports` | regexes (case-insensitive) whose match supports the leaf |
| `refutes` | regexes whose match refutes it |
| `min_weeks` | optional: a support match counts only if the same sentence states a duration at least this long ("six weeks", "3 months", "10-day") |

- **Units.** B0 reads each document a sentence or line at a time, using the same units as the chunker.
- **Negation.** A support match with a negation cue (`no`, `not`, `denies`, `without`, `negative for`, …) in the five words before it becomes a refutation, NegEx-style. A negated refute match is ignored.
- **Citations.** The cited span is the whole sentence, with its offsets, checked by stage 1. Its verdict is B0's own: `ENTAILED`, score 1.0, verifier `baseline:b0-rules-v1`.
- **Status and outcome.** Both follow §5 through `decide.leaf_status` and `decide.outcome`. `JUDGMENT` and `UNRESOLVABLE` leaves need no rule and always need judgment. Every other leaf must have one, or B0 refuses to run.
- **Confidence components.**
  - `typed_fraction` is the share of automatable leaves.
  - `retrieval_agreement` and `self_consistency` are 1.0, because one deterministic matcher has nothing to disagree with.
  - B0 sets no threshold.

**Rules file.** One JSON file per tree version: `{"tree_version": "v0", "rules": {"<criterion id>": {"supports": [...], "refutes": [...], "min_weeks": 4}}}`. The rules for LCD L34220 are written once Track A's criteria draft (A5.2) and tree v0 (A6.2) exist. Until then, B0 is tested on a test tree.

**What B0 is expected to get wrong.** This is the point of a floor:
- a near-miss with no number ("started PT last week") is not `MET`, but "PT for 6 weeks, stopped after one session" is;
- a symptom in the history reads like a current finding;
- a paraphrase without a keyword is missed.

## The tree walk, version 0 (`decide/aggregate.py`)

- **Rules implemented.** §5 rules 1, 2 and 4:
  - satisfied with `MET` leaves only → `AUTO_APPROVE`;
  - every path blocked by `NOT_MET` or `NEEDS_JUDGMENT` → `ESCALATE`;
  - otherwise → `INSUFFICIENT_DOCUMENTATION`.
- **The records request.** It names the `NOT_DOCUMENTED` leaves on the path needing the fewest records; ties go to the first child.
- **Left for C10.1:**
  - the confidence threshold (rule 5);
  - the uncertain-red-flag rule (rule 3, D-021), which needs the tree to mark its red-flag leaves;
  - a better tie-break for the records request;
  - the ADR.

## B1 (C7.1, Phase 2)

BM25, then one Nemotron extraction call per case covering all criteria, then the same tree walk, with no rerank and no stage 2. Its accepted spans get `baseline:b1-…` verdicts.
