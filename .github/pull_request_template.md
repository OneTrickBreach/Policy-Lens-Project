<!-- PLAN.md §14. Keep it short; delete any line that doesn't apply. -->

**Task:** <!-- e.g. C6.1 --> Closes #

**What changed:**
-

**Metric impact:** <!-- the numbers that moved, with CIs and the evals/results/ run, or "no eval change" -->

**How it was tested:** <!-- the real commands and their results -->
- `uv run ruff check .` and `uv run pytest -q -m "not slow"`:

**Contracts touched:** <!-- PLAN.md §7 schemas, files passed between tracks, or "none". A schema change needs its own schema/ PR. -->

**Known gaps:**

**Hard-rule check:**
- [ ] No denial outcome; NOT_MET and NOT_DOCUMENTED kept apart
- [ ] No holdout path read or written; no commercial guideline or ACR text sent to a model
- [ ] Quotes verbatim with offsets; no personal information; no secrets
