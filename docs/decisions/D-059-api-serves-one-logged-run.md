# D-059: The service serves one logged run, read-only; live decisions take only that run's cases

- **Status:** Accepted (Nov 19). Proposed by Track A, approved by Tracks B and C in #61. Decision 2's last two rules (one live decision at a time; only from the run's own pipeline) follow Track C's review there.
- **Date:** 2026-11-19
- **Decided by:** Track A

## Context
- **A10.1** (PLAN.md §12): "`api/app.py` serves precomputed decisions in PAS shape, and can run the pipeline locally on the Track C machine."
- **D-018:** the cloud service serves precomputed results and runs no local models.
- **D-008:** the holdout is opened twice, by people, and read 1's results stay confidential until read 2.
- **D-017:** free endpoints may log prompts, so only synthetic or public text is ever sent to one.
- **D-016:** a quote's offsets index the exact text the run read.

## Decision
1. **The service serves one logged run's folder** (`evals/results/<run>/`), as the runner wrote it and read-only, after the guards in `docs/specs/api.md`: no holdout read, path or case; the case files the run recorded, by SHA-256; one decision per case, under the run's tree.
2. **Live decisions** (`--live`, the Track C machine) take a case ID of the served run, never posted text. They run PolicyLens only, with the run's tree and red flags, one at a time, and aren't stored. They are served only while they come from the run's own pipeline: the first live decision whose tree, models or prompt versions differ from the logged decision's turns live decisions off for the session (Track C's review).
3. **No holdout read is served,** read 2's decisions included. Serving them after read 2 would need its own record.
4. **Dependencies:** `fastapi` in the dev group, and `fastapi` plus `uvicorn` in a new `serve` extra.

## Alternatives considered
- **Precompute the PAS responses with `pas.py`'s CLI and serve static files.** That's simpler to host, but A11.1's review page needs the same checks and the live path, so they would live in two places.
- **`POST /decide` with a posted `PARequest`,** as an EHR integration would send. But any posted text would reach the extraction model's free endpoint, which may log prompts (D-017).
- **Recompute or re-score decisions when a run loads.** The service would then drift from what the metrics counted.

## Consequences
- **The lock changes,** so the six runs `scripts/reproduce.py` compares no longer match on `uv_lock_sha256`. Their decisions and numbers are identical (checked Nov 19). Track C re-logs them on the new lock in the same pull request, so `main`'s reproduce check stays green.
- **A run whose case files change** (a regeneration) stops loading until it's re-logged. That is D-016's guarantee, not a fault.
- **A11.2 deploys** `--run <run>` without `--live` (D-018).
