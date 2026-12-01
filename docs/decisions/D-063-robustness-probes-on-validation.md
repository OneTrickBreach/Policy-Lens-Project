# D-063: Robustness probes are seeded layout and typo edits to validation's clinical notes, regenerated rather than committed, and read against a harness check and a noise floor

- **Status:** Proposed (Dec 1), by Track A. Tracks B and C agree by approving its PR.
- **Date:** 2026-12-01
- **Decided by:** Track A

## Context
- **A12.1** (PLAN.md §12): "Robustness probes (reformatted notes, typos, reordered sections)". The contract's acceptance criteria don't name robustness; this is a PLAN.md task.
- **Offsets** (D-016, PLAN.md §7.1): every text transform carries an offset map. Labels and quotes are character spans, and a document's ID hashes its text, so any edit gives each note a new ID.
- **Extraction samples at temperature 0.7, three times** (`extract/spans.py`). So a probe that makes new calls also resamples, and a flip could come from either.
- **Chunks are trimmed of whitespace** (`retrieval/chunk.py`), so a trailing newline reaches no prompt.
- **Dev-test** is the out-of-sample measure, and the team has read some of its charts (D-042). **The holdout** is never read (D-008).

## Decision
- **Four probes,** `null-v1`, `typos-v1`, `reformat-v1` and `reorder-v1` (`policylens/text/probes.py`, `docs/specs/robustness.md`). Each is seeded and changes how the clinical notes are written, never what they say. The code-written order and record stay as they are.
- **Validation only.** The probes run on validation's 80 cases, never on dev-test or the holdout.
- **Labels are carried by an offset map** (`policylens/text/edits.py`), statuses unchanged. A span that can't be carried exactly is refused, never guessed at.
- **The probe files are regenerated, not committed.** They live in `.cache/probes/` and are the same byte for byte on every run. `compare` regenerates them and checks each run's recorded hashes. No `data/` file changes.
- **Two reference arms:**
  - `null-v1` is the harness check. It hits the cache, so it must reproduce the logged decisions.
  - A resample arm (unchanged cases, every extraction call fresh) is the noise floor for the pipeline's flips.
- **Scoring:** both the logged run and each arm are rescored on today's labels by the runner's `score()`.
- **No claim is pre-registered** on the results, and nothing is tuned on them.

## Alternatives considered
- **Commit the probe cases under `data/cases/`:** that would put Track B's files and the data version in play for files that code makes again exactly. Rejected.
- **Probe dev-test:** it would add charts read by the team and spend the out-of-sample measure on a descriptive question. Rejected.
- **Edit the order and the record too:** they are forms written by code, and the adversarial pool (B10.1) already removes their parts. Rejected.
- **Read every flip as the probe's effect:** with sampling at 0.7, that overstates it. Hence the resample arm.

## Consequences
- **New code:** `policylens/text/edits.py`, `policylens/text/probes.py`, `scripts/robustness_probes.py`, with tests in `tests/text/`.
- **Track C runs the pipeline's arms on the GPU:** about 360 free extraction calls and 2 hours for three probes on 40 cases. B0's arms run on any machine.
- **The resample arm needs an empty LLM cache.** Its folder is fixed in Track C's `policylens/config.py`, so Track C chooses how: a fresh worktree, or an opt-in cache setting in its own PR.
- **The probes cover layout and typos only:** not fragmented records, faxes, abbreviations or another writer's style.
