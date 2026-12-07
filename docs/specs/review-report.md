# The review report (A11.1, Track A)

**Status (Nov 23):** built, in `policylens/api/report.py`, with the override log in `policylens/api/overrides.py` (D-061). The service (`api/app.py`, `docs/specs/api.md`) serves it. It grew out of the A8.2 wireframe (`web/wireframe/`, kept as it was), and A11.2 deploys it.

## Running it

```bash
uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-25-stage2-ablation-validation-silver-advisory
# then open http://127.0.0.1:8000/
```

A11.2 serves the same run. Its 40 cases are silver validation cases, which nobody gold-labels.
- **Since Dec 4 (A13.1),** that is C11.1's advisory arm on them: the frozen system with stage 2 advisory, as D-064 reports it. The cases come out 38 for a nurse and 2 records requests, with no approval.
- **Until then** it was the gated `-d059` run: 37 for a nurse, 2 records requests and 1 approval. C11.1's ablation shows the two runs differ only in that case's outcome: every status and citation is the same. One case's page can also be written to a file (`python -m policylens.api.report`, its docstring). That page shows the override control but turned off.

## The pages

| Page | Shows |
|---|---|
| `GET /` | the decision-support notice, how to review a case (three steps, for someone who has never seen PolicyLens: acceptance criterion 9), and every case with its recommendation, its auto-approval gate (below) and number of overrides. One line above the table says what the gate is: "a gate, not a probability" |
| `GET /cases/{case_id}` | the review report for one case (below) |
| `GET /log` | the review log: every override on the run, newest first, each linking to its rule |

## What one case's report shows (acceptance criterion 3)

- **The recommendation** in the storyboards' words ("Approved", "For a nurse", "Records requested"), what holds an escalation, and the auto-approval gate (below).
- **A decision made with stage 2 advisory** (its `stage2_mode`, D-064) carries card F3's note, "Decision support only: not approved automatically", here and on the index. When every rule on an approval path is met, the page says that auto-approval is off, so a nurse decides. A gated decision shows neither. For a records request, the records asked for.
- **The auto-approval gate (A13.2, D-066).** The structural confidence (D-005) is shown as what it does: the score rule 5 reads before a case may approve on its own (D-055).
  - **Advisory:** "Auto-approval gate: 0.46, off", and that auto-approval is off, so it decides nothing here.
  - **Gated:** the score against its verifier's recorded threshold (`decide.thresholds.threshold_for`): "clears 0.32" or "below 0.32", and that below it a nurse decides. A verifier with no recorded threshold shows the score alone.
  - **When it is 0, why,** from its parts: check 1 dropped a quote on the decision's path in an extraction reading (and, when it holds, that every quote shown passed check 1), or a part such as self-consistency is 0.
  - **Under it, the structural confidence and its parts:** typed, retrieval agreement, self-consistency, the weakest support score, and whether a quote on its path was dropped at check 1. "A gate, not a probability."
  - **On the index,** the same in a few words: "0.00 · off · check 1 dropped a quote", "0.46 · clears 0.32".
  - The Decision, `GET /cases` and the PAS response keep `confidence` and its parts as they are. Only the pages show it this way.
- **The tree,** each branch with its verbatim clause.
- **Each rule:**
  - its verbatim policy clause, with its character range in LCD L34220;
  - its type, a red-flag mark where it applies, and its claim;
  - the system's status, and the latest reviewer's status beside it once one is logged.
- **Each quote:**
  - shown in its context and marked in its source document, with a link from one to the other;
  - its two checks shown apart: check 1, found word for word in this chart (stage 1); check 2, does what it claims (stage 2, with its score and verifier);
  - and whether it counts toward the status.
- **The chart:** every quoted document in full with its quotes marked; the rest folded.
- **The provenance:** models, tree and its hash, prompt versions, commit and time.

## Overrides (acceptance criterion 7, D-061)

- **Under each rule, a form:**
  - the reviewer's status: one of the four, without the system's own;
  - a required reason, at most 1,000 characters, which asks for no names;
  - a button that logs it. The page then returns to that rule and shows the override under it.
- **The record:** the case, the rule, the system's status and the reviewer's, the reason, the run, the decision's tree hash and commit, and the time (UTC). No reviewer name, and no outcome.
- **An override changes no decision.** The Decision, its outcome and the logged run stay as they are (D-059). There is no denial to choose (D-001).
- **The log** is append-only JSONL. It is `--override-log`, else `$POLICYLENS_OVERRIDE_LOG`, else `.cache/overrides/<run>.jsonl`. The service refuses a log path inside the run, `evals/`, `data/` or the holdout. At start-up it checks that it can append to the log, and reports any lines it can't read.
- **A line that can't be read** (a torn write, a hand edit) is skipped, and `/log` says which. It hides no other override and breaks no page. An append after a torn line starts a new line.
- **Overrides never become gold labels and never enter a metric** (D-061).
- **Refused, with nothing written:**
  - an unknown case (404) or criterion;
  - a status that isn't one of the four, or is the system's own;
  - an empty or too-long reason;
  - a body that isn't a form or JSON (415), or over 16 KB (413: by its Content-Length before any of it is read, else as soon as it passes 16 KB);
  - any override once the log reaches its 2 MB cap (507). The logged ones stay.

  A form gets a short page saying why, with a link back. JSON gets a 422 with the reason.
- **Reasons are shown as text,** escaped on every page, never as markup.

## Tests

- **`tests/api/test_report.py`:**
  - the clause, type and both checks on every rule;
  - quotes marked in place, with escaping;
  - a page written to a file shows the control turned off and uses no denial wording;
  - a served page has one live form per rule, without the rule's own status;
  - logged overrides are shown under their rule, and never on another case's page;
  - the index and log pages;
  - the auto-approval gate (A13.2): "off" when advisory; "clears" or "below" the verifier's recorded threshold when gated, including a score exactly at it; the score alone for a verifier with none; why a 0 is 0; the parts kept; and the index's column, legend and short reasons.
- **Dec 7 (A13.2), on the served runs:** every case page of the dev-test advisory run (80), the validation advisory run (40) and the validation gate run (40) renders with the gate. The index reads "off" on both advisory runs (46 and 19 cases at 0, all but one because check 1 dropped a quote), and "clears" or "below 0.32" on the gate run.
- **`tests/api/test_app.py`:**
  - the pages are served;
  - an override sent as a form or as JSON is logged, then shown on the case, the log and the index, and the decision is unchanged;
  - each refusal, with nothing written;
  - reasons are escaped;
  - eight concurrent overrides are all kept;
  - the log shows only the served run's overrides;
  - where the log may live;
  - the recorded tree must be the decisions' tree;
  - for the public deployment (A11.2, Track C's notes on #69): a body past the cap is refused before it is read, the append runs off the event loop, an unreadable line is reported and skipped, a torn last line doesn't swallow the next override, a full log refuses new overrides and keeps the old, and the log is checked at start-up.
- **Nov 20, on the silver `-d059` run:** the index and all 40 case pages render. One override was logged to a scratch file, shown, and read back.

## Not here

- **The deployment:** `docs/specs/deploy.md` (A11.2, D-062), with the log on an Azure Files share and one replica at most.
- **Authentication.** Out of scope (Appendix A §6). The data is synthetic, and the log keeps no names.
- **Editing or deleting an override.** The log is append-only. A changed mind is a new override.
