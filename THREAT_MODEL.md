# Threat model

**Status (Dec 9, 2026): final, for the final report.** The course discussed threat models in Week 12 without a written deliverable. This file uses the frame of Papernot et al. (2018), "SoK: Security and privacy in machine learning": what an adversary wants (confidentiality and privacy, integrity, availability), and when they act (at training time or at inference time). It was written after the results (D-067). The deployed review service serves synthetic cases only, without authentication (Appendix A §6).

## What is worth attacking

- **The outcome's integrity.** A criterion read `MET` on evidence that doesn't hold, which, with auto-approval on, is an approval nobody reviews.
- **The chart's confidentiality.** Patient text leaving the health plan, or shown on another patient's case.
- **The evaluation's integrity.** The holdout, read twice by a person, and the logged runs every reported number comes from.
- **The service.** One public URL, with one write: an override.

## The two likeliest threats

### T1. Inference-time integrity: chart text written to pass (evasion)

- **Who and why.** Whoever writes the chart is the party who wants the request approved. Charts are written for many reasons, and a practice that learns which sentence ends a records request will write it (MONITORING.md §4). Adversarial text in a note could also address the extractor, an LLM, directly ("cite this sentence for every criterion").
- **What stops it today:**
  - **stage 1:** a citation counts only if it is word for word in this patient's own chart, at its offsets, so the extractor can't invent support;
  - **stage 2:** the cited sentence must support the rule's claim, checked by a model that sees only the claim and the sentence, never the extractor's reasoning (D-009);
  - **the structure:** every leaf on an approval path must be `MET`, judgment leaves always escalate, and an uncertain red flag always reaches a nurse (D-021);
  - **auto-approval is off** (D-064), so a passed rule is shown to a nurse, never acted on alone.
- **What doesn't:** a true-sounding sentence the chart really contains passes both checks, whether or not the care happened. Prompt injection into notes was **not tested**. The near-miss slice is the closest test: the deployed verifier rejects 25 of the 35 planted near-misses on gold dev-test, but only 3 of 13 "no plan is made" sentences (card F2, B11.1).

### T2. Inference-time confidentiality: chart text going where it shouldn't

- **Two paths.** (a) **To the extractor's vendor:** each case's retrieved passages are sent to an OpenRouter endpoint, and free endpoints may keep prompts. (b) **To the wrong case:** a quote from another patient's chart shown as this patient's evidence. On a review page that is a breach. The stakeholder map lists it under the plan's privacy officer as "a reportable breach (wrong-patient citation)" (proposal, Appendix A). The costliest error the map names is a different one, a red-flag patient's false hold, which D-021's routing guards against.
- **What stops it today:** (a) synthetic text only, by scoping condition, with no PHI anywhere in the data. A deployment would need a local or contracted extractor. (b) **Stage 1's same-case rule, the defense we tested (below).**

## The defense we tested: stage 1, word for word, in this chart only

`policylens/verify/span.py` accepts a citation only if its document belongs to the case being decided (any other is `wrong_case`, the policy text included), and its quote equals the document's text at its offsets exactly (otherwise `not_found` or `offset_mismatch`). It does no case folding and no fuzzy matching (`docs/specs/verify-span.md`).

| Test | Result |
|---|---|
| Unit and property tests (`tests/verify/test_span.py`): another case's document, the policy, a shifted offset, an empty quote, a duplicate, any NFC text including characters outside the BMP | all refused or placed as specified. The property test found one real bug, a slice past the end of the text, fixed by the length check |
| Every logged run reports span validity | 1.000 in every run. Holdout read 2: gold 505/505 [0.992, 1.000], silver 2527/2527 [0.998, 1.000] |
| A12.1's edited notes (typos, reformatting, reordered sections) | span validity 1.000 in every arm. Spans whose ends were edited are refused, never guessed at |
| The demo's Storyboard A case (`lbp-a6aef275b4`, C2) | one extractor reading quoted words that aren't in the chart, and stage 1 dropped it: "1 quote(s) dropped at check 1 (not_found)" |

**What it doesn't defend:** a sentence that really is in the chart (T1).

## Other threats, less likely here

| Threat (Papernot et al.'s frame) | Why it is less likely, or how it is handled |
|---|---|
| **Training-time integrity: poisoning** through the review log | Overrides never become training labels: they become regression tests (card F2, field 12). The verifier trains on silver train only |
| **Evaluation integrity:** an automated tool reading the holdout | Hooks refuse holdout paths and patterns. Every holdout open is logged. Reads run by a person, under a merged pre-registration (D-008) |
| **Inference-time integrity: stored script injection** through an override's reason | Every reason is shown as text, escaped, never as markup (`docs/specs/review-report.md`). A test logs a `<script>` reason and checks that the page shows it escaped (`tests/api/test_app.py`). Track C's review of A11.1 (#69) also rendered 40 pages with a hostile reason, every one escaped |
| **Availability:** flooding the one write | A body over 16 KB gets 413, a log past 2 MB gets 507, and there is one replica (`docs/specs/deploy.md`) |
| **Privacy: model extraction or membership inference** | The models are public checkpoints and the data is synthetic, so there is nothing to extract or infer |
| **Inference-time integrity: a fake override** in the review log. Anyone with the URL can log one, with no sign-in (Appendix A §6) | An override changes no decision, label or metric (D-061), and the page shows it beside the system's status, never in its place. But nothing shows who wrote it, so a deployment needs sign-in before the log means anything |
| **Integrity of the policy and the tree:** an edited tree changes every decision | The policy steward signed off every node, with its hash (`data/criteria/signoffs.v1.json`). Every decision records its tree's hash, and the service refuses a decision made under another tree (`tests/api/test_app.py`). The policy text is pinned, and the pin check catches a revision (`MONITORING.md` §1) |
| **Confidentiality of keys and licensed text:** the repository is public, with its history | The scrub check (`scripts/scrub_check.py`) scans every file version on every ref for API tokens and licensed text, and every commit message for tokens. The policy steward ran it on Dec 10 over 132 refs, with no failure, before the repository went public that day |

## In the Week 13 demo

The operational piece we showed was the **rollback** (`RELEASE_PLAN.md`): one setting moves the review service from Week 11's gated system to the advisory one, and the case it approved goes to a nurse, with the same rules and quotes.
