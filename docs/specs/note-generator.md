# Note generator v1 (B6.3)

**Status (Nov 7):** Done. The dev cases' notes are notes-v6, except 20 validation cases on notes-v5 (the first 20), all from `google/gemma-4-31b-it`.

`policylens/data/notes/` writes each case's 1–3 clinical notes with the paid Gemma 4 31B (`policylens.llm`, role `generator`, D-023). It plants the case's injections and records every planted span with exact offsets. One call per case; each answer is cached.

```bash
uv run python -m policylens.data.notes.generate --partition validation --limit 5
```

## Running all pools (B7.1)

- **Resuming.** A run keeps every slot that the partition's generation record already fills, either as itself or as the spare that replaced it. It generates only the rest, and spares already used are spent. So `--limit 80` after a 20-case run makes 60 new cases and leaves the first 20 byte for byte. A record whose case is missing from the case file stops the run. The slice minimums are checked on kept and new cases together.
- **Mixed prompt versions.** Validation's first 20 cases are `notes-v5`, and everything generated after Oct 30 is `notes-v6`. Each case's `generator.prompt_version` says which. Planning doesn't depend on the version, so the partition plan is the same.
- **Rejected attempts** are kept in each record (`rejected_attempts`, the reason for each refused attempt), so retries and their cost can be counted.
- **The holdout** (`--partition holdout`) runs only in a person's own terminal.
  - It refuses when `CLAUDECODE` is set.
  - Cases go to `holdout.jsonl` and records to `generation.jsonl`, both in the guarded holdout directory from `policylens.config` (D-031).
  - It prints counts only (`CountsOnly`). A stopped run says why without note text (`holdout_stop_message`), and nothing is written until the run ends. A rerun continues from the cache at no cost.

**`notes-v6` (Oct 30): an exam-silent visit has no Exam section.**
- **The problem.** v5 told the model to "leave out any section the instructions forbid". In 18 of 23 cached exam-silent answers it still wrote an `Exam:` heading or vital signs, and each answer was refused by the silence check and retried.
- **The fix.** v6 lists the visit note's sections explicitly, without Exam. It says the visit was documented without an examination: no note records vital signs, measurements or test findings, and the PT note describes attendance and exercises only.
- **The trial.** 4 exam-silent train slots passed on the first attempt (Oct 30).
- **The silence check is unchanged.**

**Blanket-ROS check fix (Oct 30, no prompt change).**
- **The problem.** The check refused any "ROS negative". The dev-test template `NEG-06` reads "ROS negative for" followed by a finding, which names what is absent. So the check refused the template it was asked to plant: 12 dev-test slots failed all four attempts, and the run ran out of spares.
- **The fix.** A named negative is no longer blanket, while a bare "ROS negative" still is.
- **No regeneration needed.** Prompts and cache keys are unchanged, so the rerun replays the cached answers.

## What the model sees, and what it never sees

- **It sees:**
  - the patient's age and sex;
  - the request date;
  - the rendered record (B6.2), as text;
  - the notes to write, with their dates;
  - a numbered list of content instructions written by us, one per planted item, in our own words.
- **It never sees:**
  - a criterion's claim text, the criteria tree or the policy text (experiment card F1, field 12). The generator sees criterion IDs and the structured record only, and v1 doesn't even see IDs. `policylens/data/notes/` imports no tree loader and reads no file under `data/criteria/` or `data/policies/`. A test runs the prompt builder against a tree whose claims hold a sentinel string and checks the sentinel never reaches a prompt;
  - any commercial guideline text, or anything outside the synthetic record (D-014).
- **What it returns** is JSON: `{"notes": [{"type", "date", "text"}], "spans": [{"id", "note", "quote"}]}`. Each `quote` must be one sentence copied from the note, word for word.

## Concepts (until the criteria tree exists)

A5.2's criteria aren't on `main` yet, so v1 plants by **concept**:

| Concept | Means |
|---|---|
| `RF` | any LCD red flag is present |
| `CONS` | at least four weeks of conservative care, without adequate response |
| `TX` | surgery or another aggressive treatment (e.g. injection) is under consideration |
| `ORD` | the order is signed and dated |
| `EXAM` | clinical (exam) findings are documented |
| `IMG` | no previous lumbar MRI: the imaging order's prior-imaging line, and the rendered prior MRI (`docs/specs/imaging-order.md`) |
| `PURPOSE` | the imaging order's clinical question (`docs/specs/imaging-order.md`) |

- **The generation record.** Each case's record (`data/manifests/concept/<partition>.jsonl`) holds per concept:
  - an intended status;
  - every planted span, with document ID, offsets, quote, role, injection and template ID.
- **Mapping to the tree.** Once the tree lands, a concept→leaf map turns these into `InjectionManifest`s (`data/manifests/<partition>.jsonl`) checked with `check_manifest`. Notes are never regenerated for it.
- **If the tree splits a concept** (say, duration and response as two leaves), the mapping reads the record's facts, which are stored with each case.
- **Partial response.** `CONS` counts a partial response as `MET`: improvement, but persistent pain. That is rubric question Q6 in the paper-case answers, and the record keeps the response so the mapping can change it.

**Intended status from the record and the plan:**
- **`RF`:**
  - any red flag gives `MET`;
  - otherwise a negative screen gives `NOT_MET` (70%);
  - or silence gives `NOT_DOCUMENTED` (30%; style, not a hard injection).
- **`CONS`:**
  - no care gives `NOT_MET`, and a note always states the absence;
  - under 4 weeks gives `NOT_MET`, and the PT summary line is the refuting span;
  - 4 weeks or more with no, partial or recurred response gives `MET`;
  - a planted contradiction gives `NEEDS_JUDGMENT` in silver.
- **`TX`:**
  - a referral in the record gives `MET`;
  - otherwise a note says the patient declines surgery and injections, giving `NOT_MET`;
  - when the planner picks this case's "not documented" hard injection for `TX`, the notes say nothing, giving `NOT_DOCUMENTED`;
  - on a red-flag case, `TX` is off the decision's path and goes unmentioned. That is style (`style_silent`), reported separately, not a hard injection.
  - *(Amended Oct 30: the earlier 60/40 split double-counted the "not documented" hard rate.)*
- **`ORD`:** the order document is written deterministically, not by the model. It is signed and dated (`MET`) unless an `NM-ORD-` template makes it `NOT_MET`.
- **`EXAM`:** the visit note describes the exam (`MET`), unless a "not documented" injection omits it (`NOT_DOCUMENTED`). When red flags are unmentioned, the exam names no neurological finding at all, because a normal neuro exam documents the absence of a neurological red flag (Phase 1 review).
- **`CONS` reflects all conservative care.** That is the longest of PT, NSAID and home exercise.
  - With PT under 4 weeks and an NSAID, the notes state the NSAID's real, short course, which ended with PT in the module.
  - With no PT, a note states the absence, as a `NEG-` template of the partition, and when there was an NSAID, how many days ago it started.
  - A contradiction's note side claims 4 weeks or more of PT, so that the record really refutes it.

## The plan (`injections.py`)

- **The planner.** It is seeded and stratified per partition: for each hard injection, exactly `round(rate × cases)` of the partition's cases get it, from the eligible ones.
- **Eligible** means a template's required state holds in this patient's record (`templates.py`; one predicate per template ID, tested against the catalog in `docs/difficulty-taxonomy.md`). It also means the case has no more than 3 hard injections, each on a different concept.
- **Near-miss** cases get 1 or 2 near-miss spans.
- **Slice minimums.** In dev-test the minimums are enforced: at least 40 near-miss spans in gold cases, and at least 30 compound-negation cases.

## Checks before a case is kept (`generate.py`)

- **The answer parses.** One JSON object, with the notes asked for, on the dates asked for.
- **Every instruction has a span.** Each planted instruction's quote is found verbatim in its note, after `canonical_text`, and is placed at its first occurrence. The span is built with `Document.span`, so `text[start:end] == quote` holds by construction, and stage 1 confirms it (`verify_span.check_span`).
- **Silence is really silence.** A concept planned as silent (`NOT_DOCUMENTED`) has none of its cue words in any note. For example, an omitted exam means no "strength", "reflex" or "sensation", and a silent `TX` means no "surgery", "surgeon", "injection" or "epidural".
- **On failure.** The case is retried with the next sample index, at most twice. After that it is rejected and the partition's next spare takes its place (`docs/specs/cases-splits.md`).
- **Length.** The prompt asks for visit notes of 150–300 words and other notes of 60–180. Gemma writes a little under that: visit notes of 110–145 words on Oct 30. So a note is retried only below 100 words (visit) or 40 (PT, prior visit). The prompt asks for sectioned notes (HPI, past history, medications, ROS, exam, assessment and plan), with neutral detail drawn from the record and each planted sentence inside the prose. That is `notes-v2`.
  - `notes-v1` (Oct 30, 5 cases, never committed) gave notes of 2 to 8 sentences, nearly every one a planted span. That would have made retrieval trivial (PLAN.md §16, "synthetic notes too clean").
- **Wording checks (`notes-v3`, Oct 30).**
  - No note may hold a blanket review of systems ("all other systems negative"): it is a vague red-flag screen nobody planted.
  - No note may call an episode of 12 weeks or less chronic. The prompt states the episode's age in weeks.
  - Both faults were found by reading `notes-v2` output, along with a renderer one: a history finding shown as active (renderer v2).
- **No copied wording (`notes-v4`, Oct 30).** v3 notes copied the episode-age instruction word for word in 10 of 20 cases, and a near-miss template's description in 9.
  - v4 gives the episode age as data, not a sentence.
  - It asks for every template to be paraphrased.
  - It refuses a note that contains prompt wording, or a template's description of five words or more, word for word. A near-miss that matches its own catalog text by string would make it string-matchable (experiment cards, "By source: templates").
- **More checks (Phase 1 review).**
  - **Silence.** A concept planned silent may not be mentioned anywhere except in its own planted spans. The red-flag cue list now also covers neurological and urinary words.
  - **Background facts.** No note may write a background fact in the shape of a template family unless that template is planted: other-site PT, earlier-episode care, as-needed analgesics, other-site injections, urinary history, a removed lesion, diet, flu with fever, a minor fall, a past spine consult. Past history is listed as bare items with a year.
  - **The opposite stance.** No note may argue against the planned conservative-care status outside its planted spans ("refractory to conservative management" on a `NOT_MET` case).
  - **Placement.** A repeated quote is placed at its last occurrence (labeling guide §4).
- **The rendered record is cited.** Its red-flag condition lines are planted spans of `RF`, as the PT summary line is of `CONS`.
- **Spares.** A rejected slot is filled by the partition's next unused spare, which takes the slot's pool. The generation record names the slot it replaces. The partition plan covers spares too.
- **Cost guard.** `max_tokens` is 4,000. The spend cap and price ceiling come from `policylens.llm` (D-023). A run of more than 5 cases needs `--yes`.

## Tests

The LLM is never called in tests: a fake client returns canned answers.
- **Prompts:** the claim-sentinel check; no tree or policy file is read.
- **The planner:** exact counts per partition, eligibility respected, at most 3 hard injections per case, slice minimums on a fixture dev-test partition.
- **Templates:** each template's predicate refuses a patient in the wrong state and accepts one in the right state; the code catalog equals the doc's table.
- **Spans:** a paraphrased quote is rejected and retried; a found quote gives a span whose offsets quote the text exactly.
- **Silence:** a silent concept whose cue words appear is rejected.
