# D-025: Baselines record their own verdicts under a `baseline:` verifier ID

- **Status:** Accepted
- **Date:** 2026-10-28
- **Decided by:** Track C (owner of baselines and the eval harness), for the team

## Context
The schema (PLAN.md §7.3, `CriterionResult`) lets a criterion be `MET` only on a span that is verified and stage-2 `ENTAILED`. B0 (keyword rules) and B1 (BM25 plus LLM extraction) have no stage-2 verifier by design. Under the schema as written, they could never mark a criterion `MET` or auto-approve. "Decision accuracy vs. B0 and B1" (§11.1) would then compare PolicyLens with a system that always escalates, which says nothing.

## Decision
- **Verdicts.** A baseline fills each `Evidence` with its own verdict: `support_verdict="ENTAILED"` and `support_score=1.0` for a span it accepts, with `verifier` set to an ID starting with `baseline:`. B0 uses `baseline:b0-rules-v1`, and B1 will use a `baseline:b1-…` ID.
- **Stage 1 still applies.** Baselines still run stage 1, and `span_verified` is the real result.
- **Metrics.** Stage-2 metrics (support precision, near-miss catch rate) count only verifiers whose ID doesn't start with `baseline:` (`policylens.baselines.is_baseline`). Outcome metrics (decision accuracy, coverage, false-approval rate) compare all systems.

## Alternatives considered
- **A schema change:** a "system" field on `Decision`, with the `MET` rule relaxed for baselines. It's more explicit, but it's a contract change (a `schema/` PR, a major version bump, review by A and B) for something a naming convention handles.
- **A separate, lighter decision schema for baselines:** two output formats for the eval harness, report and API to handle.
- **Leaving baselines unable to approve:** it makes the comparison meaningless.

## Consequences
- No schema change; `SCHEMA_VERSION` stays 1.0.0.
- A reader of a baseline's `Decision` must know that `ENTAILED` means "the baseline accepted it", not "a verifier checked it". The `baseline:` prefix is how anything (the eval harness, Track A's report) tells them apart. A9.1's PAS mapping and the review UI should show baseline decisions as baselines, or not at all.
