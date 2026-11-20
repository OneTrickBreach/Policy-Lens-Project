# The service (A10.1, Track A)

**Status (Nov 19):** built, in `policylens/api/app.py` (D-059). It serves one logged run, read-only, and on the Track C machine it can also decide that run's cases live. The review page is A11.1, and the deployment A11.2.

## Running it

```bash
uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-19-pipeline-validation-gold-d059
# Track C machine only: also decide the run's cases live
uv run --extra serve --extra track-c python -m policylens.api.app --run <run> --live
```

It listens on `127.0.0.1:8000` (`--host`, `--port`). FastAPI's interactive docs are at `/docs`. A run it can't serve prints `REFUSED: <why>` and exits 1, before any server starts.

## Endpoints

| Method and path | Returns |
|---|---|
| `GET /health` | the run's name, system, commit and tree hash, its case count, whether live decisions are on, and the decision-support notice |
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
4. **No denial (D-001):** the schemas hold none, and the PAS mapping certifies (A1) or pends (A4) only.

## Live decisions (Track C machine)

- `--live` builds PolicyLens on the local models (`runner.default_pipeline`: D-056's verifier, Lightning extraction under D-057 and D-058), with the run's recorded tree (hash-checked, and frozen, D-032) and its red flags.
- **Refused for any other system:** a B0, B1 or classical run, or a run with another row's scorer. Live decisions wouldn't reproduce its decisions.
- **Only the run's own pipeline.** `--live` always builds today's pipeline, so each live decision's tree hash, models and prompt versions must equal the logged decision's for that case (the same values `config.json` records). The commit and the time may differ. On an earlier pipeline run (the `-c10` runs, say, before D-056's gating), they differ, and a live decision could differ from the logged one for reasons other than the case. The first difference turns live decisions off for the session: that call and every later one answers 409, naming what differs, and `/health` reports `"live": false`. The logged decisions are still served. Serve a run logged with today's pipeline instead (on Nov 19, the `-d059` runs).
- **One at a time.** The endpoints are sync, so FastAPI runs them in its threadpool. A lock keeps live decisions to one at a time, so two calls never run the GPU models or the LLM cache at once.
- **Only the run's own cases,** all synthetic. No endpoint takes text, so nothing but synthetic case text reaches an LLM (D-017).
- **A live decision isn't stored or logged.** Logged runs come only from the runner.

## Dependencies

- `fastapi` in the dev group, so CI tests the app with its `TestClient`, and `fastapi` plus `uvicorn` in the `serve` extra, for running it and for A11.2's container.
- **The lock changes** (FastAPI, Starlette, uvicorn, opentelemetry-api). So the logged runs' `uv_lock_sha256` no longer matches, and `scripts/reproduce.py` reports "not the same environment" for each of its six runs, with their decisions and numbers identical. Track C re-logged them on the new lock in this pull request (the `-d059` runs, Nov 19), so `scripts/reproduce.py` matches all six again (D-059).

## Not here

- **The review page** (A11.1) and the static site (`web/`). A11.1 adds the chart and the override log.
- **Deployment** (A11.2). It serves a run without `--live` (D-018).
- **Authentication.** The service binds to `127.0.0.1` by default and serves synthetic data only. A11.2 decides what the public deployment needs.
