# Monitoring

**Status (Dec 9, 2026): final, for the final report.** The course discussed monitoring and drift in Week 12 without a written deliverable. This file records what the project checks today, the drift signals a deployment would watch, and the triggers for retraining. **It was written after every result was in** (D-067), so its thresholds bind a next version, never the one reported. The system serves synthetic cases only, and nothing here has run on live traffic.

## 1. The checks that run today

| Check | Where it runs | What it catches |
|---|---|---|
| The CI gate (`scripts/fast_gate.py`, `docs/specs/eval-gate.md`) | every push and pull request | a code change that moves a metric on the recorded fast subset |
| The reproduction (`scripts/reproduce.py`) | CI | B0, B1 or the pipeline giving a decision or number other than its logged run's |
| The report's table (`scripts/results_table.py`) | CI, as a test | card F2's or F3's logged numbers no longer following from their recorded verdicts |
| The data version (`scripts/data_version.py check`) | CI | any committed data file changed without a recorded change |
| The row freeze (`evals/row_freeze.json`) | CI | a frozen candidate's files edited after Nov 19 |
| The policy pin (`python -m policylens.ingest.lcd --check`, D-038) | by hand, before a rebuild | a new version of LCD L34220's policy text on the CMS site |
| `/health` (`docs/specs/deploy.md`) | after every deploy (the script checks it) | the wrong run served, stage 2 not advisory, or live decisions on |
| The holdout guards (`.claude/hooks/`, `evals/holdout_reads.log`) | every tool call, and every holdout open | an automated tool reading or writing the holdout |
| The review log (`/log`, `/overrides`) | on every override | what nurses change, rule by rule, with their reasons |

## 2. The drift signals

Gama et al. (2014) separate a change in the inputs, P(X), from a change in what the right answer is for an input, P(y | X), which is concept drift. PolicyLens can drift both ways, and also in itself, because one of its parts is a model on someone else's server.

| Signal | Kind | Baseline | Status |
|---|---|---|---|
| **Extraction drift:** criterion statuses that flip between a weekly re-draw of 40 fixed silver validation cases and the last accepted draw | the system itself (the free extractor) | same-night noise between two draws of the same prompts: 97/400 statuses (0.24, Wilson upper 0.29) and 4/40 outcomes (A12.1) | **measured.** A draw on Dec 1 against the logged Nov 19 run flipped 134/400 (0.335), above the noise floor's upper bound |
| **Policy revision** | concept drift: the rule itself changes | the pinned policy text's SHA-256 (`data/policies/manifest.json`) | built: the pin check |
| **Override rate per rule:** nurses' overrides on a leaf, per week | concept or input drift, seen through people | the verifier's dev-test disagreement with gold, per leaf | the log exists; the weekly rate isn't computed yet |
| **Outcome mix:** the weekly shares of escalations and records requests | input drift | dev-test's: 39 escalations and 1 records request of 40 gold cases | not built |
| **Support-score shift:** the distribution of check 2's scores on cited quotes, per leaf | input drift | the dev-test distribution, per leaf | not built |
| **Span validity:** below 1.000 is a bug, never drift | stage 1 | 1.000 in every logged run, read 2 included | built: every run reports it |

## 3. When to retrain

Verifier v2 is trained, or the system re-validated, when any of these fires:
1. **The policy changes.** The pin check fails on the policy text. Then the tree is rebuilt and re-checked (F1), the affected leaves relabeled, and the verifier retrained and re-checked (C9.3) before anything is served.
2. **Extraction drifts.** Two weekly draws in a row flip more statuses than the noise floor's upper bound (0.29). Then the extraction calls are re-recorded and card F3 re-run on a fresh test set before the new answers are trusted. **This trigger would already have fired:** the Dec 1 draw flipped 0.335 against Nov 19. The rows stayed frozen, because the course's comparison was fixed (A12.1 reported it as drift, read 2 carried it as a known limit), and so the system was never retrained.
3. **The gold audit falls short.** Each month, nurses label a random sample of 40 escalated cases, and 40 auto-approved ones if auto-approval is ever on. If the sample's support precision is below 0.794, the deployed verifier's dev-test Wilson lower bound, as a point, the verifier is retrained.
4. **Nurses override one rule much more than the tests predicted:** a leaf's override rate is more than twice its dev-test disagreement, over at least 30 overrides.

**New training data** comes from the gold audit and from new gold labels, never from the overrides (§4).

## 4. A feedback loop the deployed system could create

**Records requests teach practices what to write.** When PolicyLens asks for records showing four weeks of conservative care, a busy practice learns which sentence ends the request. Boilerplate such as "patient has completed four weeks of conservative management" would then appear in charts whether or not the care happened. It is a real chart sentence that does support the claim, so stage 1 and stage 2 both pass it. The system would be shaping its own future input (card F3, field 12).
- **How monitoring would catch it.** Watch the share of supporting quotes, per leaf, that are near-duplicates across different patients' charts (the same 8-word run in many charts). Synthetic notes, written by one model, set a high baseline, so the alert is a rise against the system's own first months, not against dev. A rise on C2 after records requests is the loop. The gold audit in §3, which reads the whole chart and not just the quote, is the check that the care behind the sentence happened.
- **The loop it avoids by design:** overrides are never training labels. Only escalated cases reach a person, so training on overrides would teach the verifier only from cases it already doubted, while its confident mistakes would never be seen (card F2, field 12). Overrides become regression tests instead.

## 5. Who, and how often

- **Weekly:** the extraction re-draw (about 120 free calls) and the outcome mix. **Monthly:** the gold audit. **On every change:** CI. **Before any rebuild:** the policy pin.
- **Owner:** the ML engineer role, which was Track C's in this project. **After Dec 15, 2026 the repository is unmaintained,** and none of these runs.
