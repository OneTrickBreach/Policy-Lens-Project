# The service (A10.1, Track A)

**Status (Nov 20):** built, in `policylens/api/app.py` (D-059). It serves one logged run, read-only, and on the Track C machine it can also decide that run's cases live. Since A11.1 it also serves the review report's pages and logs the reviewer's overrides outside the run (`docs/specs/review-report.md`, D-061). A11.2 deploys it on Azure Container Apps (`docs/specs/deploy.md`, D-062).

## Running it

```bash
uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-19-pipeline-validation-gold-d059
# Track C machine only: also decide the run's cases live
uv run --extra serve --extra track-c python -m policylens.api.app --run <run> --live
```

It listens on `127.0.0.1:8000` (`--host`, `--port`). `--run` defaults to `$POLICYLENS_RUN`, which the container sets. FastAPI's interactive docs are at `/docs`. The review log is `--override-log`, else `$POLICYLENS_OVERRIDE_LOG`, else `.cache/overrides/<run>.jsonl`. A run it can't serve, or a log it won't or can't write, prints `REFUSED: <why>` and exits 1, before any server starts. Lines of the log it can't read are reported by number at start-up, and skipped.

## Endpoints

| Method and path | Returns |
|---|---|
| `GET /` | page: how to review a case, and the run's cases (A11.1) |
| `GET /cases/{case_id}` | page: the case's review report, with a live override form per rule (A11.1) |
| `GET /log` | page: the review log, newest first (A11.1) |
| `GET /overrides` | the run's logged overrides as JSON, oldest first (A11.1, D-061) |
| `POST /cases/{case_id}/overrides` | logs one override, sent as a form (redirects 303 back to the rule) or JSON (201 with what was logged). A refused override is 422, a body past 16 KB is 413 (by its Content-Length, before it is read), and a full log is 507. Nothing is written (`review-report.md`) |
| `GET /health` | the run's name, system, commit and tree hash, its case count, the stage-2 mode its decisions record (`stage2_mode`: `gate`, `advisory`, `mixed` or `not recorded`), whether live decisions are on, and the decision-support notice |
| `GET /cases` | each case ID with its outcome and structural confidence (D-005), sorted |
| `GET /cases/{case_id}/decision` | the run's `Decision` (`schemas/results.py`), as logged |
| `GET /cases/{case_id}/claim-response` | the same `Decision` as a PAS-shaped `ClaimResponse` (`api/pas.py`, D-051): A1 or A4, never A3 |
| `POST /cases/{case_id}/decide` | with `--live`: a new `Decision` from the pipeline, with its `ClaimResponse`, not stored. Without it: 501. Once live decisions are off (below): 409 |

A case the run doesn't hold is 404.

## What it serves

- **Any logged run with decisions,** as `eval/runner.py` writes it: B0, B1, the classical rows and PolicyLens. On Nov 19, every decision run in `evals/results/` loads; folders with no `decisions.jsonl` (stage-2 runs, trials, curves) are refused.
- **The run's own decisions, as logged.** Nothing is recomputed or re-scored, so the service shows what the metrics counted.

## Guards, all before anything is served

1. **Never the holdout (D-008):**
   - a holdout read's folder (`<date>-read-N`, `eval/holdout.py`) is refused by its name, before any file in it is opened. Its config's `read` or `holdout_files` key refuses it too, whatever the folder is called;
   - every input the run recorded passes the runner's `refuse_holdout` before it is opened;
   - a case whose split isn't `dev` is refused.
2. **The cases are the run's.** Each case file the run recorded must match its SHA-256 in `config.json`, so every quote's offsets index the text the run read (D-016). A run whose case file has changed since won't load until it is re-logged.
3. **One decision per case:** none for a case outside the run's cases or pools, none twice, none missing, as many as the config records, and each under the run's tree hash.
4. **The tree is the decisions' tree** (A11.1). The tree file the run recorded is read, hash-checked, and must hash to the tree the decisions name, so the report shows the rules they were decided under.
5. **No denial (D-001):** the schemas hold none, the PAS mapping certifies (A1) or pends (A4) only, and an override chooses among the four criterion statuses.
6. **The run is never written** (D-059). The review log is refused inside the run, `evals/`, `data/` or the holdout (D-061).

## Live decisions (Track C machine)

- `--live` builds PolicyLens on the local models (`runner.default_pipeline`: D-056's verifier, Lightning extraction under D-057 and D-058), with the run's recorded tree (hash-checked, and frozen, D-032) and its red flags.
- **Refused for any other system:** a B0, B1 or classical run, or a run with another row's scorer. Live decisions wouldn't reproduce its decisions.
- **Only the run's own pipeline.** `--live` always builds today's pipeline, so each live decision's tree hash, models and prompt versions must equal the logged decision's for that case (the same values `config.json` records). The commit and the time may differ. On an earlier pipeline run (the `-c10` runs, say, before D-056's gating), they differ, and a live decision could differ from the logged one for reasons other than the case. The first difference turns live decisions off for the session: that call and every later one answers 409, naming what differs, and `/health` reports `"live": false`. The logged decisions are still served. Serve a run logged with today's pipeline instead (on Nov 19, the `-d059` runs).
  - **A live decision takes the served run's stage-2 mode** (A13.1, `pipeline_decider`). The pipeline gates (D-056). On an advisory run, the deployed one since Dec 4, each live decision is made advisory from its own criterion results, as read 2 makes it (D-064). So no live case auto-approves, and it compares with the logged decision mode for mode. On a gated run (`-d059`), live decisions gate.
- **One at a time.** The endpoints are sync, so FastAPI runs them in its threadpool. A lock keeps live decisions to one at a time, so two calls never run the GPU models or the LLM cache at once.
- **Only the run's own cases,** all synthetic. No endpoint takes text, so nothing but synthetic case text reaches an LLM (D-017).
- **A live decision isn't stored or logged.** Logged runs come only from the runner.

## Dependencies

- `fastapi` in the dev group, so CI tests the app with its `TestClient`, and `fastapi` plus `uvicorn` in the `serve` extra, for running it and for A11.2's container.
- **The lock changes** (FastAPI, Starlette, uvicorn, opentelemetry-api). So the logged runs' `uv_lock_sha256` no longer matches, and `scripts/reproduce.py` reports "not the same environment" for each of its six runs, with their decisions and numbers identical. Track C re-logged them on the new lock in this pull request (the `-d059` runs, Nov 19), so `scripts/reproduce.py` matches all six again (D-059).

## Not here

- **Deployment:** `docs/specs/deploy.md` (A11.2, D-062). It serves a run without `--live` (D-018), with the review log on an Azure Files share.
- **Authentication.** Out of scope (Appendix A §6). The service binds to `127.0.0.1` by default and serves synthetic data only, and the override log keeps no names. The deployment runs without it (D-062).
