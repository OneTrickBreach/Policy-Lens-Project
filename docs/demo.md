# The showcase: demonstrating the acceptance criteria (A13.1, Track A)

**Status (Dec 4):** the order of play for Dec 8 (E13.2). Contract, the team's commitments: "At the Week 13 showcase (December 8, 2026) the team demonstrates every acceptance criterion in Appendix A, Section 7, or states in writing beforehand which one is not met and why." Criterion 5's statement is `docs/acceptance.md` (#81).

**The originator picks.** Specification §7: "The originator picks the cases and citations on the day, from the dev pool, without seeing them in advance; holdout cases are never shown." So:
- the team prepares no list of cases, and nothing in this document or its script picks, lists or suggests one;
- before Dec 8 the originator opens no manifest, sheet or per-case result;
- every result is shown as it comes, and the outcome is recorded as it comes.

## What runs where

| What | Where | Shows |
|---|---|---|
| The review URL | https://policylens.icyriver-f9328f3b.northcentralus.azurecontainerapps.io (Track C's subscription) | The frozen system's 40 silver validation cases, stage 2 advisory (D-064), with overrides (`docs/specs/deploy.md`) |
| `scripts/demo_case.py CASE_ID` | Any laptop with the repository, `uv run --extra serve` | Any validation or dev-test case, or a scored adversarial copy, from the frozen system's logged runs, as stage 2 advisory |
| `scripts/demo_case.py CASE_ID --live` | The Track C machine (GPU, weights, the LLM cache, the OpenRouter key), `uv run --extra serve --extra track-c` | The same case run again by the frozen pipeline, advisory, with whether it matches the logged decision. A case no logged run decided (train, a dropped copy) needs it |

`demo_case.py` writes the case's review page to `.cache/demo/<case>.html`, opens it, and prints:
- the outcome;
- the records requested;
- each rule's status.

It reads only `data/cases/dev/` and the logged runs, never a holdout file (D-008), and it prints no label.

**Why advisory everywhere.** Card F3's rule found no eligible candidate, so auto-approval is off (D-064, Amendment 4). The URL serves C11.1's advisory arm. `demo_case.py` makes any gated decision advisory, as read 2 does. A live decision, from the service or the script, takes that mode too. So no case shown on Dec 8 auto-approves, and each page carries "Decision support only: not approved automatically".

## Before Dec 8

- [x] **Read 2's results are committed** (criterion 8), after its pre-registration merged (#80, Dec 4). Done Dec 4 (#90).
- [x] **The URL serves the advisory run.** `/health` shows `stage2-ablation-validation-silver-advisory`, 40 cases, `"stage2_mode": "advisory"` and `"live": false` (Track C's redeploy after #84). Done Dec 4: image `f5f3bc7a78c4`.
- [x] **The Track C machine runs `--live` once** (done Dec 4: "Live: the same as logged", on #88), on a case Track C picks for the check (Track C isn't the originator). The LLM cache and the OpenRouter key are in place. That first `uv run --extra serve --extra track-c` also syncs the serve extra into the GPU environment, so it happens before the showcase, not during it.
- [x] **Criterion 10's dry run is done** on a member's laptop with no GPU (below): Dec 4, Track A's laptop, Windows 11.
  - A fresh clone at `db8ad7f`, in a path with a space, followed the README as written: `uv sync --locked`, then `uv run python scripts/reproduce.py`.
  - It printed `Reproduced` in 17 s: all six logged validation runs, every decision and number. It ran on Python 3.12.16, where the runs were logged on 3.12.10, so the CPU path holds across patch versions (`uv.lock` af85ebafe1ee).
  - `git status` stayed clean.
- [x] **Criterion 5's statement is merged** (`docs/acceptance.md`, #81) and given to the originator in writing. Done Dec 4.
- [ ] **The originator hasn't looked** at the manifests, the tagging sheets, or any per-case result of dev-test or the adversarial pool.

## On the day

Open the URL a minute early: the container scales to zero, so the first request starts it. Then go criterion by criterion. The originator names each case or citation.

| # | The originator picks | Run | What shows it |
|---|---|---|---|
| 1 | 5 dev cases, by ID | `demo_case.py <ID> --live` on the Track C machine (or without `--live` on any laptop), or a case on the URL | Each outcome is "For a nurse" (`ESCALATE`) or "Records requested" (`INSUFFICIENT_DOCUMENTATION`). It is never "Approved", since auto-approval is off (D-064), and never a denial, which no schema holds. Then `uv run pytest tests/schemas/test_contract_guards.py tests/schemas/test_evidence_and_results.py -k denial`: the denial-guard tests pass, as in CI |
| 2 | 5 citations on those cases | Each case's page: "show in the chart" | The highlighted text is the quote, in this patient's own document. Committed span validity is 1.00: `span_validity` in read 2's `metrics.json` and in the dev runs |
| 3 | 3 rules on a page | The page | Each shows its policy clause (LCD L34220, with its character range), each quote in context, the rule's type, and the two checks apart: "found word for word in this chart" and "does what it claims" |
| 4 | 2 cases with a planted near-miss or negation, from the injection manifests under `data/manifests/` (dev-test's is `dev-test.jsonl`) | `demo_case.py <ID>` | The affected rule isn't "Met", and the case isn't approved |
| 5 | A case with its conservative-care record removed: a copy whose `transform` is `pt-missing-v1` in `data/manifests/pt_missing_sources.jsonl` (B10.1) | `demo_case.py <ID>` (`--live` for the one dropped copy) | The check is run as written. The written statement (`docs/acceptance.md`) says it isn't met in general: on 2 of the 8 scored copies, the outcome is a records request with conservative care in the list; most escalate instead |
| 6 | A rule typed `JUDGMENT` or `UNRESOLVABLE`, and a case that depends on it | The frozen tree, `data/criteria/criteria_tree.v1.json`: C13 (`repeat_mri_needed`) is v1's one `judgment` leaf. Then `demo_case.py <ID>` | The rule is always "Needs judgment", and the page says it always needs a nurse's judgment; the case escalates |
| 7 | A rule on a case on the URL | The URL: choose a status and a reason, then "Log override" | The override and its reason show under the rule and on `/log`. It changes no decision (D-061) |
| 8 | The final numbers | `evals/results/<date>-read-2/` and `git log` | Every §4 metric with its Wilson interval, gold and silver apart. The read's commit comes after its pre-registration's: compare `git log -1 --format=%ci -- evals/preregistration/read-2.md` with the results folder's first commit |
| 9 | A classmate | The URL, with no help | The index's "How to review a case", then any case |
| 10 | A member's laptop with no GPU | The README, followed as written, ending in `uv run python scripts/reproduce.py` | "Reproduced": the evaluation re-runs from cached model outputs and matches the committed dev metrics |

## If something fails

- **The URL is slow:** it is starting. Wait for `/health`.
- **The URL is down:** run the same run locally (scope cut 3): `uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-25-stage2-ablation-validation-silver-advisory`, or Docker (`docs/specs/deploy.md`).
- **The Track C machine isn't there, or a live call fails:** drop `--live`. The logged decision is the frozen system's own, and criterion 10 shows the logged runs re-run from cached outputs.
- **`demo_case.py` says a case isn't a dev case any logged run decided:**
  - for a train case or a dropped copy, use `--live` on the Track C machine;
  - a holdout case is never shown.
- **Anything not met on the day** is recorded as it happened. The originator confirms acceptance, or lists the criteria not met, in writing within three days (Contract Clause 7).
