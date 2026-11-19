# Baselines (C6.2, C7.1)

What PolicyLens is measured against (PLAN.md §11.1). Both produce schema-valid `Decision`s through the same tree walk as the full system (`policylens/decide/`, version 0), so the outcome metrics compare like with like. Their verdicts are their own, under a `baseline:` verifier ID (D-025).

## B0: keyword and rule matcher (`baselines/b0_keywords.py`)

No AI and no retrieval. For each leaf, a **rule**:

| Field | Meaning |
|---|---|
| `supports` | regexes (case-insensitive) whose match supports the leaf |
| `refutes` | regexes whose match refutes it |
| `min_weeks` | optional: a support match needs a duration stated near it ("six weeks", "3 months", "10-day", "1 yr") |
| `negation_window` | optional, default 5: how many words before a match a negation cue reaches, within its clause. A review-of-systems list ("denies saddle anesthesia, bowel or bladder dysfunction, or lower extremity weakness") needs more |
| `on_negation` | optional, `refute` (default) or `ignore`: whether a negated support refutes the leaf or says nothing. `ignore` is for a leaf where a partial denial settles nothing |

- **Units and clauses.**
  - B0 reads each document a sentence or line at a time, using the same units as the chunker.
  - Within a sentence, a clause ends at `;`, "but", "despite", "however", "although", "though", "except", "yet" and "aside from". Negation and duration are read only inside the match's clause.
- **Negation.**
  - A support match becomes a refutation, NegEx-style, when a negation cue sits in the five words before it (or the rule's `negation_window`), in its clause. With `on_negation: ignore` it says nothing instead. The cues are `no`, `not`, `nor`, `never`, `none`, `without`, `deny`/`denies`/`denied`/`denying`, `refused`, `declined`, `negative for`, `absence of`, `free of`, and any `…n't`.
  - "Not improved despite PT for 6 weeks" isn't negated: "despite" ends the clause.
  - A negated refute match is ignored.
- **Duration.** With `min_weeks`, B0 looks for a stated duration within six words of the match, in its clause.
  - A long-enough duration **supports**.
  - A too-short one **refutes**, so the leaf is `NOT_MET`, never `NOT_DOCUMENTED` (D-002).
  - No duration says nothing. In "back pain for 3 months; started PT last week", the 3 months aren't the PT's.
- **Citations.** The cited span is the whole sentence, with its offsets, checked by stage 1. Its verdict is B0's own: `ENTAILED`, score 1.0, verifier `baseline:b0-rules-v1`.
- **Status and outcome.** Both follow §5 through `decide.leaf_status` and `decide.outcome`. `JUDGMENT` and `UNRESOLVABLE` leaves need no rule and always need judgment. Every other leaf must have one, or B0 refuses to run.
- **Confidence components.**
  - `typed_fraction` is the share of automatable leaves.
  - `retrieval_agreement` and `self_consistency` are 1.0, because one deterministic matcher has nothing to disagree with.
  - B0 sets no threshold.

**Rules file.**
- One JSON file per tree version: `{"tree_version": "v0", "rules": {"<criterion id>": {"supports": [...], "refutes": [...], "min_weeks": 4}}}`, loaded as a `RuleSet`.
- B0 refuses rules written for another tree version.
- **Who writes them.** Track C writes every version, v1 included (agreed with Track A on Oct 31), and Track A reviews each one as card F3's baseline row.
  - **Why not Track A, as first planned.** Tuning means reading validation against silver, and the 30 shared gold cases are validation cases. Track C's labeler is already unblinded there (D-033). If Track A tuned B0 too, κ would have no blind pair left.
  - **Against sandbagging.** Track A checks that the rules keep to the policy's words and aren't weakened. B0's reported numbers come from dev-test, whose code-written wording it is never tuned on (Track B's G1).
  - The matcher stays Track C's.

**Rules v0** (`policylens/baselines/rules/b0_rules.v0.json`, tree v0). It was tuned on the validation partition only: never on dev-test, train or the holdout. On validation it was checked against silver as Track B's leaf rules define it (`docs/specs/silver-labels.md`), approximated from the concept manifests, because `data/gold/silver_dev.jsonl` didn't exist yet. Each leaf reads:

| Leaf | Supports | Refutes |
|---|---|---|
| C2 conservative care (`min_weeks` 4) | physical therapy, physiotherapy, home exercise, conservative management, an NSAID by name; the rendered `PT for …` care-plan line, taken whole because it states its weeks at the end | negation, a too-short duration, or a treatment "started today" |
| C15 aggressive treatment | a referral or consultation for surgery or an injection, "findings will decide …", or a clinical question about a red-flag cause (malignancy, infection, cauda equina, weakness) | declining or avoiding surgery or injections, "non-invasive care" |
| C4, C5, C6 red flags (`negation_window` 30, `on_negation` `ignore`) | the policy's own words for the group's items | only a whole-list denial ("Red flags: none", "no red flags"), as in silver's `red_flag_group` rule |
| C8 signed order | "signed and dated", "electronically signed", "physician signature: <date>" | a pending or missing signature, "unsigned" |
| C9 findings documented (`on_negation` `ignore`) | an exam that shows or reveals something, straight-leg raise, tenderness, strength, sensation or reflexes described, or a coded deficit | none: a normal exam is still documented |
| C10 treatment change | the order's "Clinical question:" line, "findings will decide" | none |
| C12 first lumbar MRI | "Prior lumbar imaging: none", "no prior MRI" | a prior lumbar MRI, in the order or the record |

- **Kept to the policy's words.** Each red-flag rule matches the policy's own terms for the group's items, plus their usual spellings. Bare "neoplasm" is out, because a benign neoplasm isn't cancer.
- **Blindness.** This section names no case content on purpose. The shared gold cases are validation cases, and annotators must not learn what was planted there before they label (`docs/labeling-guide.md`, section 2).
- **On validation** B0 v0 agrees with that silver on 79 of 80 outcomes, and makes no approval silver disagrees with. That number is a tuning-set number, so it's optimistic. Dev-test changes the note phrasings and near-miss templates, but not the rendered record and order lines (`docs/difficulty-taxonomy.md`, "Partitions"), so expect much of it to carry over.

**Rules v1** (`policylens/baselines/rules/b0_rules.v1.json`, tree v1, Nov 1).
- **Tuned on the 40 silver validation cases only:** never on train, dev-test or the holdout, and never on the gold-pool validation cases. It was checked against Track B's silver labels (`track-b` 377189a).
- **Starting point:** v0's rules, with these changes:

| Leaf | Change from v0 |
|---|---|
| C4, C5, C6 | A denial now refutes (rubric v1: a screen refutes the red flags it covers, whole or in part), so `on_negation` is back to its default. The whole-screen refutation also reads the train and validation wordings of the screen line ("…: negative", "serious spinal pathology"). C6 adds a strength line that is worse than at the previous visit (a progressive deficit), and refutes on an intact, symmetric or normal strength, sensation and reflex exam |
| C8 | The order's signature line in its train and validation wordings |
| C10 | The order's question line in its other wordings, and "MRI requested to …" |
| C12 | v0's refutation "prior lumbar MRI" also matched "Prior lumbar MRI: none", 13 times; it now skips a "none". The support reads the "none" lines in their other wordings |
| C15 | Also supported by any C4–C6 support: a documented red flag means the MRI isn't for uncomplicated disc disease (silver's `presumed_purpose`). A denied red flag says nothing about C15 (`on_negation` `ignore`, `negation_window` 30); its refutations stay explicit |

- **On those 40 cases** B0 v1 agrees with silver on 34 of 40 outcomes, with 12 approvals and none that silver disagrees with. All 6 disagreements escalate where silver reads `INSUFFICIENT_DOCUMENTATION` (4) or `AUTO_APPROVE` (2). This is a tuning-set number, and optimistic.
- **Where B0 and silver still read a line differently.** These are left to Track A's review rather than tuned away:
  - **A too-short course** (C2, 3 leaves): B0 reads `NOT_MET` by its duration rule; silver reads `NOT_DOCUMENTED`.
  - **A review-of-systems denial** such as "No fever" (C5, 3 leaves): B0 refutes; silver reads `NOT_DOCUMENTED`.
  - **A present red flag beside a screen denying other items** (C5, 2 leaves): `decide.leaf_status` reads support plus refutation as `NEEDS_JUDGMENT`, so the case escalates. Silver applies rubric v1's screen exception and reads `MET`. Whether the tree walk should apply that exception is C10.1's.
  - **A past, resolved fever reads as current** (C5, C15): one of the errors listed below.

**Rules v2** (`policylens/baselines/rules/b0_rules.v2.json`, tree v1, Nov 2). B0's verdicts follow Track A's Nov 2 rubric calls (D-040), made as the rubric steward after round-1 κ came in low on C2, C10 and C15. Only C2 and C10 change; every other leaf is v1's.

| Leaf | Change from v1 |
|---|---|
| C2 | **Call 3:** one quote must show four weeks of care and symptoms still present. A support now also needs a persisting-symptom phrase in its sentence (`persisting`: "without improvement", "persistent", "pain returned", "partial relief", …). A care line ("PT for sciatica: 12 sessions, …, 6 weeks") or a completed course alone says nothing. It also reads a course of "therapy" without "physical".<br>**Care shorter than four weeks says nothing** (`too_short: ignore`): the rubric reads it as `NOT_DOCUMENTED`, as Track A confirmed on Nov 2. So v1's "started … today" refutations go too. A denial of care still refutes.<br>**Call 4:** an episode onset under four weeks before the request refutes (`onset_refutes`, the same check as stage 2's, D-043) |
| C10 | **Call 1:** a question line or "MRI requested to …" supports only when it names a treatment decision ("guide", "plan", "inform") or a suspected diagnosis to confirm or rule out ("evaluate for", "assess for", "rule out", "exclude").<br>**Track A's correction (D-044):** it also supports when it asks for the cause of a red-flag finding it names ("Assess the cause of new motor weakness in the leg"). D-044 counts any item of C5's or C6's claim: weakness, a deficit, foot drop, retention, incontinence, saddle or perineal sensory loss, night pain, weight loss, fever or chills. Plain "numbness", sciatica and back pain are the presenting complaint, so they don't count. C10 is needed on every path, so the strict reading would send a documented neuro red flag to a records request (F3).<br>Characterizing a known diagnosis ("Characterize degenerative disc disease", "Assess the extent of …"), or a question about the presenting complaint alone ("evaluate low back pain"), says nothing |
| C15 | Unchanged: a patient's refusal already refutes (call 2) |

- **Where the patterns come from:** the calls and the 40 silver validation cases' wordings. Train's wordings, the same templates, were also seen while surveying, so train is no longer a fully untuned check on C2 and C10.
- **On the 40 silver validation cases** (`2026-11-03-b0-v2-validation-silver-d044`, with D-044's C10 reading), 33 of 40 outcomes agree with silver (v1: 34). B0 makes 10 approvals, none of them false.
  - **v1's three C2 disagreements are gone:** a too-short course now reads `NOT_DOCUMENTED`, as silver does.
  - **The 12 new leaf disagreements are all where silver keeps a reading the calls changed:**
    - on C2, 5 cases have only a care line (silver `MET`, B0 `NOT_DOCUMENTED`);
    - on C2, in 2 more, silver's `NEEDS_JUDGMENT` sets a completed course with no word on symptoms against a too-short care line, and B0 now counts neither;
    - on C10, 5 question lines characterize a known diagnosis or name none.
  - **D-044's reading** turned C10 `MET` on the 2 "cause of new motor weakness" questions, as silver reads them. It changed no outcome. The run before it, `2026-11-03-b0-v2-validation-silver`, is kept as recorded.

    Track A's PR #8 review, part 2, brings silver to D-040. B0 is then rescored, with no rule change.
  - The C9.1 metrics there: escalation precision 11/15 = 0.73, red-flag false holds 2/5, refuting-citation precision 145/190 = 0.76.
- **On silver after Track A's part 2** (`2026-11-03-b0-v2-validation-silver-part2`, labels from `track-b` 90c223c), 35 of 40 outcomes agree with silver, and there are no false approvals.
  - Every C10 leaf now agrees, and all but 2 on C2: silver now reads them as B0 v2 does.
  - What's left is B0's known misses on the red flags and C15.
- **Next:** Track A reviews v2 as card F3's baseline row, now that part 2 is in. B0 is scored on dev-test only after that.

**What B0 is expected to get wrong.** This is the point of a floor:
- "PT for 6 weeks, stopped after one session" is `MET`;
- a duration in a neighbouring clause joined by a comma can still be read as the PT's;
- a symptom in the history reads like a current finding;
- a paraphrase without a keyword is missed.

**B0 v2 as frozen: Track A's review (Nov 17, F3/b0, PR #47).** Track A froze B0 v2 as tuned on validation, with no v3. A v3 would be another validation trial by a tuner who read validation's answers (D-033), and B0 is the floor, never deployed.

It follows rubric v1 on these points:
- C2's one-quote rule;
- the dated onset (D-043);
- red-flag screens;
- D-044's C10 and D-040's C15 declines;
- C8 pending or unsigned;
- C9's coded deficit.

**Known deviations, all toward approval,** to read with F3's dev-test results:
- **C6:** plain weakness, foot drop, sensory loss, "neurologic deficit" or "nerve root compromise" means `MET`. Rubric Q8 needs a cauda-equina sign, or a deficit that is bilateral or worsening; with no side, grade or course it is `NEEDS_JUDGMENT`.
- **C4:** any fall means `MET`. Q7 needs a documented bone risk for minor trauma.
- **C10:** "Clinical question: evaluate for / assess for …" means `MET` whatever it names. By D-040 and D-044, no diagnosis means `NOT_DOCUMENTED`.
- **C15:** a contingent referral means `MET` (Q19), and plain weakness means `MET` (Nov 9 note to Q8).
- **C5:** "cancer" with no check of whose (family history, screening).

**Routing deviations** (a records request in place of a nurse): three readings come out `NOT_DOCUMENTED` where the rubric says `NOT_MET`:
- C10 "won't change the plan";
- C2 "< 4 weeks" with no dated onset;
- C8 "awaiting signature".

F3/b0's frozen files include `verify/temporal.py` and `retrieval/chunk.py`, which other rows use too. A change to either re-freezes F3/b0.

## The tree walk, version 0 (`decide/aggregate.py`)

`decide.outcome(tree, results, red_flags=...)` takes one `CriterionResult` per leaf, so it sees the spans as well as the statuses.
- **Rules implemented.** §5 rules 1 to 4:
  - satisfied with `MET` leaves only, and every span on every `MET` result accepted by stage 2 → `AUTO_APPROVE`. A `MET` result that also carries a verified span stage 2 didn't accept blocks approval → `ESCALATE`. That covers a near-miss next to a real support and a refutation stage 2 couldn't confirm; the exception is a REFUTES span judged `CONTRADICTED`. That is what rule 1 and the `Decision` schema both require. It costs coverage, and C10.1 should measure how much;
  - every path blocked by `NOT_MET` or `NEEDS_JUDGMENT` → `ESCALATE`;
  - a red-flag leaf that needs judgment → `ESCALATE`, never a records request (rule 3, D-021). The tree schema can't mark red-flag leaves yet, so `red_flags` is a required argument naming them. It is passed by every caller, recorded in each eval run, and must name leaves of the tree;
  - otherwise → `INSUFFICIENT_DOCUMENTATION`.
- **The records request.** It names the `NOT_DOCUMENTED` leaves on the path needing the fewest records; ties go to the first child.
- **Left for C10.1:**
  - the confidence threshold (rule 5);
  - rule 3's other trigger, "the three extraction samples disagree" (C8.2);
  - a schema field marking red-flag leaves in the tree, to replace the `red_flags` argument. That's a `schema/` PR reviewed by Track A;
  - a better tie-break for the records request;
  - the ADR.

## B1: BM25, one LLM call, stage 1 (`baselines/b1_naive.py`, C7.1)

- **Retrieval.** BM25 finds the top 5 chunks per criterion, querying with the leaf's claim plus its policy text.
- **Extraction.** One call per case covers every criterion (`extract/spans.py`):
  - The model sees the criteria and the retrieved chunks, numbered P1, P2, ….
  - It answers with JSON items of criterion, passage, verbatim quote and stance, and nothing else. It is never asked how sure it is (D-005).
  - Model: the free Nemotron 3.5 Lightning (role `extraction_fast`), with prompt version `extract-v3`, `max_tokens` 8192 and a thinking budget of 3,000 tokens. Without the budget, 2 of the 7 fixture cases ran out of tokens.
  - `extract-v3` (Nov 2, D-043) starts the prompt with the case's request date and asks the model to read every date and duration as of that day, so an onset line can be cited against C2's four weeks.
  - **No JSON response format.** The free Lightning endpoint takes neither `response_format` nor structured outputs (its supported parameters on Nov 2), so the answer's JSON is only asked for in the prompt. An unreadable answer is retried once instead.
- **Parsing.** `<think>` blocks and code fences are tolerated. A short criterion ID ("C2" for "C2.conservative_mgmt") is read as its leaf when it names exactly one. An item for an unknown criterion or passage, with an empty quote or with another stance is dropped, with a reason in the trace. A quote is placed inside the passage it came from; if it isn't there, stage 1 searches the whole document.
- **A passage field that isn't one ID** (C8.2, Nov 1). `extract-v1`'s answer shape read `"passage": "<P1, P2, ...>"`, and the model answered with lists such as "P1, P4" or with blanks: 26 dropped items on 5 train cases. `extract-v2` asks for one ID per item, which ended the lists and blanks on the same cases; 10 items then had no passage key at all.
  - **How the parser reads one.** A list (in a string or as JSON), a blank, or no passage key at all is read only where the quote sits at exactly one place in the chart: among the passages it names, or among all of them when it names none. Overlapping chunks that hold the same place count once.
  - **Otherwise it is dropped** as an unknown passage, as before: no known ID, the quote at no place, or at two (copy-forward text).
  - **The trace** lists each read as `passages_read`. Stage 1 still checks every quote.
- **Verification.** Stage 1 checks every candidate. Accepted spans get B1's own verdict, `baseline:b1-direct-v1` (D-025); there is no stage 2 and no rerank. Rejected ones stay on the result for audit.
- **Failure.** If the call fails or its answer can't be read, every criterion of the case is `NEEDS_JUDGMENT`, so the case escalates. A failure is never read as silence (D-002). A missing cache entry offline, the daily free limit or a paid-model refusal stops the whole run instead, because it would fail every case alike.
- **One retry** (C8.2, Nov 1). An answer that can't be read, or that hit the token limit, is sent again once before it counts as a failure. On Nov 1, 34 of 160 calls on 40 validation cases failed.
  - The retry is the same request at the same temperature, with seed 1000 + the sample index. That makes it a new draw and its own cache entry.
  - Most unreadable answers (21 of 30) stopped right after a complete item, without the closing `]}`. They are never patched: an answer that stopped early may have lost an item, and a lost item isn't silence.
  - The trace says why a call was retried (`retried`, or `samples_retried` for the pipeline), and the run's metrics count `extraction_retries` beside `extraction_failures`.
- **Dropped items aren't silence either.** Some items in an answer are unusable: an unknown passage, an empty quote, a bad stance, or a non-string ID.
  - If such an item names a criterion, that criterion becomes `NEEDS_JUDGMENT`: it might have been the refutation.
  - If it names no known criterion, it could have been a refutation of a criterion that now reads `MET`. So every criterion becomes `NEEDS_JUDGMENT`, and the case escalates and never auto-approves on a lost refutation.
  - Stage-1 rejections are different. An unverifiable quote is no evidence (§5).
  - **An item that says nothing is silence** (C8.2, Nov 1). Such an item has no quote and no stance (missing, blank or "none") and no keys beyond the four asked for. It is the model's "nothing for this criterion": 59 of 865 items on 40 validation cases. It cites and claims nothing, so it is neither dropped nor evidence, whatever its passage field says. The trace lists each one as `read_as_nothing`.
  - **An item with a stance but no quote, or with other keys, is still dropped.** It may have been the refutation.
- **Model.** B1 runs the free fast extraction model (`--extraction-role`, default `extraction_fast`). PolicyLens's extraction model is still undecided (D-017). Once it is chosen, B1 should run the same role, so that B1 versus PolicyLens compares architectures, not models. Until then, any comparison has to say the models differ.
- **What B1 is expected to get wrong.** It takes the model's word for every verified span. On the fixtures it cited "patient reports completing six weeks of PT" and missed the discharge note saying 2 of 12 visits, so it approved a contradiction. Stage 2 and the three extraction samples (Phase 3) are there to catch that.

## Card F3's classical row: the hook (`baselines/classical.py`, Nov 15)

Track B's classical model (a logistic regression per criterion, card F3) lives in Track B's module and runs as `run_eval.py classical --classical <package.module:factory> --classical-arg <weights>`. The hook does four things:
- it gives the model the chart only (case ID, request date, documents);
- it names the model by its weights' hash;
- it runs stage 1 on every span the model cites;
- it builds the Decision with the same tree walk and routing as B0, B1 and PolicyLens, then applies rule 5 at the model's recorded threshold.

Per leaf:
- an accepted span is the model's own verdict (ENTAILED, under `baseline:<name>@<hash>`, D-025), so stage-2 metrics leave it out;
- a span it doesn't accept is NOT_ENTAILED, so the leaf needs judgment (D-054). That is how it marks an uncertain red flag;
- a leaf with no readings is NOT_DOCUMENTED.

Its confidence is card F3's for this row: the lowest predicted probability on the approval path, and 0 with no approval path. The interface is in `docs/specs/eval.md`, "Other rows' models".
