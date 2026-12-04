# Decision records

Every non-obvious choice gets a short record: context, decision, alternatives, consequences. These are the answers to "why did you do it this way?" in reviews and the final presentation.

## Index

| ID | Decision | Status |
|---|---|---|
| D-001 – D-013 | The founding decisions (never deny, absence ≠ not met, two-stage verification, structural confidence, holdout read twice, …) | Frozen; recorded in [PLAN.md §8](../../PLAN.md#8-decisions-already-made) |
| [D-014](D-014-policy-source-medicare-lcd.md) | Primary policy source: Medicare LCD L34220 instead of a commercial guideline | Accepted |
| [D-015](D-015-fhir-evidence-as-canonical-text.md) | Structured FHIR evidence is cited through a canonical text rendering | Accepted |
| [D-016](D-016-offset-semantics.md) | Offsets are code points into NFC, LF-normalized text; IDs carry a content hash | Accepted |
| [D-017](D-017-llm-roles-openrouter.md) | LLM roles (notes, extraction, judge) on OpenRouter's free tier for now | Accepted |
| [D-018](D-018-deploy-azure-container-apps.md) | Deploy on Azure Container Apps via Azure for Students | Accepted |
| [D-019](D-019-commit-generated-case-text.md) | Generated case text is committed to git | Accepted |
| [D-020](D-020-labeling-rubric-instead-of-clinical-reviewer.md) | A labeling rubric per criterion, instead of a clinical reviewer | Accepted |
| [D-021](D-021-red-flag-routing.md) | A clear red flag auto-approves; a doubtful one goes to the nurse, never to a records request | Accepted |
| [D-022](D-022-reading-of-never-determinations.md) | "Never determinations" bars automated adverse determinations, not auto-approval | Proposed, awaiting the instructor |
| [D-023](D-023-paid-gemma-for-note-generation.md) | Note generation uses the paid Gemma 4 31B endpoint, with a price ceiling and a spending cap | Proposed: in use, awaiting A and B |
| [D-024](D-024-branch-workflow-without-protection.md) | One branch per person, merge commits, CI on every push, and no branch protection on `main` | Proposed: in use, awaiting A and B |
| [D-025](D-025-baselines-record-their-own-verdicts.md) | Baselines record their own verdicts under a `baseline:` verifier ID; stage-2 metrics skip them | Accepted |
| [D-026](D-026-policy-pin-hash.md) | The policy pin hashes the CMS page with its two per-request values blanked | Proposed: awaiting Track C |
| [D-027](D-027-complete-record-undocumented-care-in-copies.md) | Every case carries its complete rendered record; undocumented conservative care exists only in PT-missing copies | Accepted |
| [D-028](D-028-holdout-branch-exposure-in-pr-1.md) | Holdout red-flag membership was exposed through PR #1; it is removed from history and disclosed, not re-drawn | Accepted |
| [D-029](D-029-html-parser-for-the-lcd.md) | The LCD is parsed with Python's built-in HTML parser, not Docling | Proposed: awaiting Track C |
| [D-030](D-030-tree-v0-and-the-drafting-model.md) | Tree v0 comes from the steward's list; the free Nemotron 3.5 Super drafts alongside for the A7.1 sign-off | Proposed: awaiting Tracks B and C; contract question settled (meets F1) |
| [D-031](D-031-holdout-generation-run-and-paths.md) | Holdout generation is run by a person, and everything it writes stays in the guarded holdout directory | Accepted |
| [D-032](D-032-signoff-and-freeze.md) | A sign-off covers the node as shown; a frozen tree's hash is recorded and checked in CI | Accepted |
| [D-033](D-033-track-c-validation-manifest-exposure.md) | Track C read the validation concept manifests while tuning B0; it is disclosed, and its labels on validation are flagged | Accepted |
| [D-034](D-034-order-wording-banks-by-partition.md) | The imaging order's code-written lines use two wording banks: one for the tuning partitions, one for the scored partitions | Accepted; screen-line bullet superseded by D-036 |
| [D-035](D-035-tree-v1-frozen.md) | Criteria tree v1 is frozen (`tree_sha256` c1bdb2801804…), with its sign-offs and rubric v1 | Accepted |
| [D-036](D-036-banked-red-flag-field-on-the-order.md) | The order carries a red-flag field again, banked and varied like its other lines | Accepted |
| [D-037](D-037-code-written-record-extras.md) | Code adds a weakness exam result and an onset citation to the record after the notes; a coded weakness alone is a doubtful red flag in silver | Accepted |
| [D-038](D-038-pin-check-guards-the-policy-text.md) | The pin check passes when only the page around the policy changes; a changed policy text still fails | Accepted |
| [D-039](D-039-reranker-orders-fusions-passages.md) | The pipeline's reranker orders fusion's top passages instead of choosing them (C8.4) | Accepted |
| [D-040](D-040-rubric-v1-after-the-settle-call.md) | Rubric v1 after gold round 1's settle call: a named suspected diagnosis meets C10, a refusal refutes C15, C2 needs one quote and counts a dated onset | Accepted |
| [D-041](D-041-paid-inkling-judge-comparison-only.md) | The stage-2 judge uses the paid Inkling Small endpoint, for card F2's comparison only, with a cap per run | Accepted; Track A checked all four of its conditions |
| [D-042](D-042-dev-test-gold-labeled-before-the-row-freeze.md) | Round 1 labeled 20 dev-test gold cases before the row freeze: disclosed, leak-checked at the freeze, and no more dev-test labeling until then | Accepted |
| [D-043](D-043-onset-date-check-on-temporal-leaves.md) | Code, not the NLI model, reads a dated onset against the request date on temporal leaves; extraction gets the request date | Accepted, with Track A's three asks built |
| [D-044](D-044-c10-cause-of-a-red-flag-finding.md) | C10 counts a clinical question asking the cause of a red-flag finding it names; the presenting complaint alone stays not documented | Accepted |
| [D-045](D-045-five-percent-bound-reported-not-certified.md) | The 5% false-approval bound is reported, not certified, on the 200-case silver holdout: at about 23% approvable, 200 cases can't reach the 73 approvals it needs; C2's one-quote rule is an F3 limitation. One record, with Track B's same-night record folded in | Accepted |
| [D-046](D-046-ci-gate-replays-recorded-model-outputs.md) | The CI eval gate runs the real pipeline code on every model output recorded for 20 gold validation cases; truncated answers are cached and dense scores are float64, so the replay is exact | Accepted |
| [D-047](D-047-stage-2-advisory-after-c9-3.md) | Stage 2 is advisory: it disagrees with gold support labels on 43% of spans (C9.3), so a case that would auto-approve goes to a nurse until a verifier passes on settled gold dev, in its own record | Accepted; Track A confirmed it Nov 4, with two additions |
| [D-048](D-048-steward-labels-the-gold-holdout-in-read-1.md) | The evaluation steward labels the 40 gold holdout cases by hand, as read 1's first step, through the read-1 loader; sealed and hashed before any read 1 metric | Accepted |
| [D-049](D-049-amendment-1-gold-count-and-instructor-access.md) | Amendment 1: 100 gold cases by Nov 10 and the last 20 dev-test cases by Nov 20; the instructor and teaching assistants as read-only collaborators; NDA §3's last sentence covers holdout material, not development data | Accepted |
| [D-050](D-050-amendment-2-kappa-after-the-row-freeze.md) | Amendment 2: after the row freeze, a criterion below κ 0.70 is reported as a limitation, with its κ, instead of rewritten; the instructor approved it by email | Accepted |
| [D-051](D-051-pas-shaped-response.md) | The PAS-shaped response: a FHIR ClaimResponse whose review action is typed A1 or A4 only, so A3 (not certified) can't be built; outcome always `complete`; no X12 reason codes; a decision-support notice on every response | Accepted |
| [D-052](D-052-policy-text-hash-restores-the-page.md) | The manifest pins the policy text's full SHA-256, so the text is compared without the pinned page, and a fresh clone restores the git-ignored page from a download of the pinned text; amends D-038 | Proposed |
| [D-053](D-053-holdout-silver-refreeze-b9-2-rules.md) | Re-freeze the holdout silver with the B9.2 rule fixes: a person regenerates the silver labels and manifests, and `refreeze-holdout` records their new hashes under this record, with every other frozen file unchanged | Accepted by Tracks A and C, Nov 14 |
| [D-054](D-054-decision-rules-v1.md) | The decision rules v1 (C10.1): leaf status, readings, sample consensus, the tree walk and rules 1 to 4, the stage-2 mode and the records request, all in `policylens/decide/`; a verified span stage 2 didn't accept makes a leaf `NEEDS_JUDGMENT`, never `NOT_DOCUMENTED` | Accepted Nov 17 (Track A: routing matches D-021; two records-request fixes made) |
| [D-055](D-055-confidence-v1-and-operating-point.md) | Confidence v1 (the weakest structural component, 0 when a citation on the path failed stage 1), rule 5 per verifier (none recorded: approves nothing), and the operating point rule: the lowest threshold with no false approval in either dev pool; 0.3161 for C10.3's verifier; frozen at the row freeze, before dev-test is scored | Accepted Nov 17 (Track B Nov 15, Track A Nov 17) |
| [D-056](D-056-verifier-v1-passes-c9-3.md) | C10.3's fine-tuned verifier passes C9.3 on settled gold validation (0.079 disagreement vs the pinned model's 0.438); stage 2 gates with it from Nov 17 | Accepted Nov 17 by Track A, on three conditions: the archive and the re-record met, the known limits for read 2's pre-registration (C12.1); stage 2 gates with v1 |
| [D-057](D-057-track-c-settings-at-the-row-freeze.md) | Track C's settings at the row freeze: extraction_fast (Lightning) for B1 and PolicyLens; each F2 row at its own context width (deep and classical 0, judge ±1, baseline its trials' choice); the judge may use fp4, its one provider's only build | Accepted for Track C's rows, Nov 17; Track B approved #49, Track A agreed to decisions 2 and 3; decision 1 departs from Appendix A §2, and Amendment 3 (D-058, signed Nov 18) covers it |
| [D-058](D-058-amendment-3-extraction-model.md) | Amendment 3: in Appendix A §2, F2, the free Nemotron 3.5 Lightning extracts quotes, not Nemotron 3 Super, as every run and recording does (D-057) | Accepted Nov 18: signed by all three (Track A opened #55; Tracks B and C approved it) |
| [D-059](D-059-api-serves-one-logged-run.md) | The service (A10.1) serves one logged run, read-only, after its guards (no holdout read, path or case; the recorded case files by SHA-256; one decision per case); live decisions take only that run's cases, on the Track C machine, one at a time and only from the run's own pipeline; FastAPI in the dev group and a `serve` extra | Accepted Nov 19: Tracks B and C approved it in #61 |
| [D-060](D-060-adversarial-subset-transforms.md) | The adversarial subset's transforms: T1 without vague durations (9), T2 prior imaging removed (17), T3 clinical question removed (13: 8 on the red-flag path, 5 on the conservative path with the V4 plan sentence, Nov 19), and 3 "doesn't over-ask" copies for T3 only (none for T2) | Accepted by Track B, Nov 18; Track C approved it in #64, Nov 19 |
| [D-061](D-061-review-log-of-overrides.md) | The reviewer's overrides (A11.1) go to an append-only review log outside the run: case, rule, both statuses, a required reason, the run and the time, with no reviewer name and no outcome; an override changes no decision; overrides never become gold labels or enter a metric | Accepted Nov 23: Track C in #69, with five notes done in A11.2 (#73); Track B confirmed in #73 |
| [D-062](D-062-deploy-from-a-bundle-built-locally.md) | The deployed image (A11.2) is built from an allowlist bundle (the committed code, the run, and the case and tree files it recorded), with Docker on the deployer's machine, since ACR Tasks don't run on Azure for Students; one replica, scale to zero, the review log on an Azure Files share, no authentication; any member's subscription can host | Accepted Nov 23: Tracks B and C approved it in #73 |
| [D-063](D-063-robustness-probes-on-validation.md) | Robustness probes (A12.1): seeded typo, layout and section-order edits to validation's clinical notes, with labels carried by offset maps; the files regenerated in `.cache/probes/`, not committed; read against two draws of the pipeline's noise floor (the null arm: the logged run's prompts, every call fresh; a resample arm: the unchanged cases with no cached answer), while B0's null arm must reproduce its logged run; no dev-test, no holdout, nothing tuned | Accepted Dec 3: Tracks B and C approved it in #78 |
| [D-064](D-064-card-f3-no-candidate-eligible.md) | Card F3's rule on dev-test (field 10, before read 2): no candidate is eligible (B0, classical and B1 have false approvals, and every candidate's escalation precision is below 0.70 in some pool), so field 11's fallback applies: auto-approval is switched off, and PolicyLens runs with stage 2 advisory. The headline moves to escalation quality and citation accuracy, so the originator is told in writing, and Amendment 4 is needed for the final report | Accepted |

## Adding a record

1. Copy [`template.md`](template.md) to `D-NNN-short-title.md`, using the next free number.
2. Keep it short: about 5 to 15 lines of substance.
3. Add a row to the index above in the same pull request.
4. Never edit an accepted record's decision. Supersede it with a new record and link both ways.
