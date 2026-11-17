# D-054: The decision rules v1 (C10.1): from verified evidence to an outcome

- **Status:** Accepted (Nov 17). Proposed by Track C, which owns aggregation (PLAN.md §5, C10.1), on Nov 14.
  - **Track A reviewed it on Nov 17,** because §5's routing rules and D-021 are Track A's. Rules 3 and 4.3 match D-021.
  - Track A asked for two routing fixes to the records request (Decision 6), made before acceptance. The record was still proposed, so they are amended here rather than in a superseding record.
- **Date:** 2026-11-14
- **Decided by:** Track C, with Track A (routing)

## Context
- **PLAN.md §5 says what the rules must do,** and "Track C finalizes these in C10.1 and records them as an ADR." Since Nov 3, v0 has run them, but split between `decide/aggregate.py` and `pipeline.py`, with one choice left open: what a verified span stage 2 didn't accept means.
- **C10.1 moves every rule into `policylens/decide/`, behavior unchanged.** The pipeline, B1 and the gold derivation call it. After the move, `scripts/reproduce.py` reproduces every logged decision and number, silver and gold.

## Decision
The rules, in the order they run (`decide/aggregate.py`, `decide/confidence.py`):

1. **Leaf status** (`leaf_status`). A span *qualifies* when it passed stage 1 and stage 2 judged it `ENTAILED`.
   - Qualifying `SUPPORTS` only → `MET`.
   - Qualifying `REFUTES` only → `NOT_MET`.
   - Qualifying spans on both sides → `NEEDS_JUDGMENT`.
   - `JUDGMENT` and `UNRESOLVABLE` leaves → always `NEEDS_JUDGMENT`.
   - Nothing qualifies, but a span passed stage 1 → `NEEDS_JUDGMENT`. **This settles the open question:** §5's "no surviving evidence" means nothing survived stage 1. That matches §7.3, where `NOT_DOCUMENTED` has no verified evidence, and the schema enforces it. The chart does say something, so a nurse looks instead of the provider being asked for records (D-002).
   - Nothing passed stage 1 → `NOT_DOCUMENTED`.
2. **One reading** (`reading_status`), for one sample or for the union of the samples.
   - **An unusable item makes the leaf `NEEDS_JUDGMENT`:** an item dropped for the leaf, or one naming no criterion (B1's rule).
   - **So does a citation stage 1 rejected,** when its stance could have changed the status (`LOST_MATTERS`):
     - any stance, on a `NOT_DOCUMENTED` leaf;
     - a refutation, on a `MET` leaf;
     - a support, on a `NOT_MET` leaf.
3. **The samples combined** (`combined_status`; the evidence is the union of the samples').
   - With no usable sample, the leaf is `NEEDS_JUDGMENT`.
   - **Rule 3's "the samples disagree" (D-021):** on a red-flag leaf, samples that disagree, with one reading it `MET` or `NEEDS_JUDGMENT`, make it `NEEDS_JUDGMENT`. Refuted against silent isn't doubt.
   - A leaf is `MET` only if at least 2 samples (`MIN_MET_READINGS`) read it `MET`, so no approval rests on a single reading.
4. **The tree and the outcome** (`outcome`, `status_outcome`). `AND` needs every child and `OR` any; the rules apply in order:
   1. **`AUTO_APPROVE`:** the tree holds on `MET` leaves, and no `MET` leaf carries a span that passed stage 1 but that stage 2 didn't accept. The one exception is a `REFUTES` span judged `CONTRADICTED` (`unconfirmed`). Otherwise the case escalates.
   2. **`ESCALATE`:** every satisfying path is blocked by `NOT_MET` or `NEEDS_JUDGMENT`.
   3. **`ESCALATE` for a red flag (D-021):** a red-flag leaf that needs judgment escalates, never a records request. The red-flag leaves come from `data/criteria/red_flags.v1.json` and are passed explicitly.
   4. **`INSUFFICIENT_DOCUMENTATION`:** only records are missing.
   5. **Rule 5, the confidence threshold:** C10.2's, recorded in its own record.

   A clearly documented red flag approves on its own `OR` branch under rule 1, with no four-week wait.
5. **Stage-2 mode** (`case_outcome`). In `"advisory"` mode (D-047), a case that would auto-approve escalates instead, and nothing else changes. `"gate"` returns only under D-047's conditions.
6. **The records request** (`missing_items`, `missing_for_a_path`):
   - **The path asked for.** Under an `OR`, a child that already holds needs nothing. Otherwise the request is for the first open child in the tree's order. The tree puts the no-red-flag path (C14) before the red flags under C1, so a chart silent on both asks for conservative-care records, not for a red flag (Track A's decision 5, `data/criteria/draft.md`).
     - Before Track A's review this was "the fewest leaves, first child on a tie". With C2, C15 and C4–C6 all `NOT_DOCUMENTED`, that asked only for C4's trauma records, one leaf against the care path's two.
     - It matters for B10.1's copies with no red-flag screen. Acceptance criterion 5 needs conservative care in their missing list.
   - **The wording** is Track A's records request for each leaf (`criteria.routing.missing_item`, `data/criteria/requests.v1.json`, A8.1), in place of "Records showing: <the leaf's claim>". A tree with no matching requests file (the test fixtures) keeps the claim. B0, B1, the pipeline and the classical hook all call this one function.
   - Only `INSUFFICIENT_DOCUMENTATION` carries a list.
7. **No denial outcome exists (D-001), and `NOT_MET` never stands in for `NOT_DOCUMENTED` (D-002).** Property tests check both on tree v1 (`tests/decide/test_rules_v1.py`):
   - every status assignment gives one of the three outcomes;
   - a records request names only `NOT_DOCUMENTED` leaves, and those records would complete a path;
   - a doubtful red flag never asks for records;
   - refuting a silent leaf never turns an escalation into a records request.

## Alternatives considered
- **A verified, unaccepted span reads `NOT_DOCUMENTED`** (§5's letter, read loosely). The schema forbids it, and it would ask a provider for records the chart already holds (D-002).
- **List missing records on escalations too.** That would be useful to a nurse, but it changes every logged decision and is a reviewer-UI choice (A11.1). It is left for Track A's report, which can derive the list from the statuses.
- **Keep the rules split between modules.** Then no single place would match this record, and B1, the derivation and the pipeline could drift apart.

## Consequences
- **No metric changes from the move (Nov 14).** Every logged run reproduced as it was.
- **Track A's two routing fixes (Nov 17) change the missing lists** in logged decisions, never an outcome. They are re-logged together with D-056's gating switch, once.
- **`docs/specs/pipeline.md` points here.** The sample rule (`MIN_MET_READINGS`) stands until C10.2 shows the confidence threshold covers it, and C10.2 decides whether to keep it.
- **Track A reviewed** the routing points, rules 3 and 4.3, against D-021 (Nov 17): they match. Its two changes are Decision 6's.
