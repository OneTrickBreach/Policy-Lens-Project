# D-061: The reviewer's overrides go to an append-only review log, outside the run, and change no decision

- **Status:** Accepted (Nov 23). Track C accepted it in A11.1's review (#69), with five notes that A11.2 carries out (below). Track B confirmed it in A11.2's pull request (#73).
- **Date:** 2026-11-20
- **Decided by:** Track A

## Context
- **A11.1** (PLAN.md §12): "a per-criterion override control with its reason (logged; acceptance criterion 7)". Criterion 7: "The override and its reason appear in the review log. The originator enters one and reads the log."
- **D-059:** the service serves one logged run, read-only. Logged runs come only from the runner.
- **D-001:** no denial outcome, anywhere. **D-018:** the cloud service runs no local models.
- **The deployed demo** (criterion 9) is opened by people outside the team, who may type anything into a form.

## Decision
1. **Each override is one JSON line** in a review log: the case, the criterion, the system's status and the reviewer's, a required reason (at most 1,000 characters), the run's name, the decision's tree hash and commit, and the time (UTC). It records **no reviewer name and no outcome**.
2. **An override changes nothing else.** The Decision, the case's outcome and the logged run stay as they are. The page shows the reviewer's status beside the system's, and the log is append-only. **Overrides never become gold labels and never enter a metric.**
3. **The log lives outside the run and the data:**
   - it is `--override-log`, else `$POLICYLENS_OVERRIDE_LOG` (A11.2's Azure Files share), else `.cache/overrides/<run>.jsonl` (git-ignored);
   - a path inside the run, `evals/` or `data/`, or a holdout path, is refused before the service starts.
4. **The status is one of the four criterion statuses, and must differ from the system's.** There is no denial to choose (D-001).
5. **The form needs no new dependency.** The service reads the form body itself, so `uv.lock`, and every logged run's `uv_lock_sha256`, stay as they are.

## Alternatives considered
- **Recompute the outcome after an override.** The page would then show PolicyLens deciding on the reviewer's input. The reviewer decides, and the log records how they read each rule.
- **Keep the log in the browser** (`localStorage`). Only that browser would see it, so the originator couldn't read a log of the overrides a classmate entered at the showcase.
- **Write the override into the run's folder.** That breaks D-059's read-only run, and `scripts/reproduce.py` would no longer match it.
- **FastAPI's `Form` fields.** These need `python-multipart`, which changes the lock and forces another re-log of the six reproduce runs.

## Consequences
- **New code:** `policylens/api/overrides.py` (the record and the log), the override form in `api/report.py`, and in `api/app.py` the pages `GET /`, `GET /cases/{id}` and `GET /log`, plus `GET /overrides` and `POST /cases/{id}/overrides`.
- **The tree check:** the service now loads the run's recorded tree at start-up, and refuses a run whose tree file isn't the tree its decisions name.
- **A11.2** mounts an Azure Files share and sets `$POLICYLENS_OVERRIDE_LOG`, so the log survives restarts and scale-to-zero (D-062).
- **For the public deployment** (Track C's notes on #69, done in A11.2):
  1. the service checks an override's `Content-Length` before reading its body, and reads no more than 16 KB;
  2. a line of the log that can't be read is reported by its number and skipped, so it hides no other override and breaks no page. The service also checks the log at start-up, and won't start on a log it can't write;
  3. it runs one replica at most, since the log's lock covers one process. The log has a 2 MB cap (about 1,400 overrides), past which an override is refused (507) and the logged ones are kept;
  4. the append runs off the event loop (`run_in_threadpool`);
  5. overrides never become gold labels and never enter a metric (decision 2).
- **Spec:** `docs/specs/review-report.md`.
