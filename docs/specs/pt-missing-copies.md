# PT-missing copies (B10.1, first part)

**Status (Nov 22):** T1 of the adversarial pool (`docs/specs/adversarial-subset.md`, D-060): 9 copies. Vague-duration sources are now skipped, since silver already reads them as `INSUFFICIENT_DOCUMENTATION` under D-054's routing. That drops 3 of the Nov 1 copies and adds 2. The command is now `policylens.data.adversarial`, which writes the whole pool. The gold labels are in (`data/gold/adversarial_dev.jsonl`), and 1 T1 copy is dropped from the scored pool. Copies dropped after labeling aren't replaced, because labeling is closed: that's why the scored adversarial pool is 35, not PLAN.md's ~40, and why acceptance criterion 5 rests on 8 T1 copies.

Acceptance criterion 5 (specification §7): *a case with its conservative-care record removed* gives `INSUFFICIENT_DOCUMENTATION`, with that criterion in the missing list. In the gold and silver pools the rendered record always documents conservative care that happened (`docs/difficulty-taxonomy.md`), so that case has to be built. `policylens/data/pt_missing.py` makes about 10 such copies of dev cases. They are the first part of B10.1's adversarial pool, which later grows to about 40 (PLAN.md §9.4). The tool is built and tested in Phase 1, right after B6.4 commits the first 20 dev cases. The copies themselves need dev-test source cases, and the first 20 are validation cases. So the copies are made when dev-test is generated, in B7.1's bulk run, which needs no extra paid calls.

## Which cases are copied

A source case must be one where removing conservative care, and nothing else, changes the outcome to `INSUFFICIENT_DOCUMENTATION`:
- **The source pool.** It is a case in the **dev-test** partition, as card F3's gate uses copies of dev-test cases. Gold sources come first. The expected yield is low: about 27% of cases pass the record conditions, and fewer once near-miss, order and contradiction blockers are counted, so roughly 6 of the 40 gold dev-test cases. Silver dev-test cases make up the rest of the 10. It is never a holdout, train or validation case.
- **The source outcome.** Its outcome, derived from gold by `eval/derive.py`, is `AUTO_APPROVE` through the conservative-care path:
  - no red-flag leaf `MET` or doubtful;
  - every other leaf on that path `MET`.
- **Candidates before gold exists.** `eligible()` reads the source's generation record: RF `NOT_MET`; CONS, TX, ORD and EXAM `MET`; IMG and PURPOSE `MET`, so the order's prior-imaging line (C12) and clinical question (C10) are on the chart; no contradiction; no vague duration (D-060); and no refuting span outside RF.
- **No overlap.** No sentence in its notes holds both conservative-care evidence and another criterion's evidence, so removing one never removes the other. Sources that fail this are skipped, not edited by hand.
- **The draw.** Sources are drawn with a fixed seed from the eligible cases, and the seed and the list are recorded.

## What the copy removes

**All** conservative-care evidence is removed, because conservative care is more than PT. If NSAIDs or home exercise stayed, the criterion could still read `MET`. It is removed from both layers:
- **The rendered record.** The copy drops:
  - the PT referral, the PT visit `Procedure`s, the PT `CarePlan` and its summary line;
  - the NSAID `MedicationRequest`s and their summary line;
  - the home-exercise `CarePlan` activity.

  Every other resource is re-rendered unchanged.
- **Every note.** Each note is split into sentences by a deterministic splitter, and every sentence holding a term from the lexicon below is dropped. No LLM is involved, so the copy is reproducible and costs nothing.

## The copy as a case

- **IDs and pool.**
  - An opaque `case_id`, drawn like every other case's, so nothing in the ID says "copy";
  - the same `patient_id`;
  - `pool = "adversarial"`, `split = "dev"`.
- **Partition.** The copy stays in its **source case's partition**: same patient, same partition (experiment cards, "By person").
- **Provenance stays out of the case.** The `generator` field is the same shape as any case's. The source case, the transform (`pt-missing-v1`) and the lexicon version go to a side file, `data/manifests/pt_missing_sources.jsonl`, which no system under test is given, like the manifests.
- **One leak remains.** `PARequest.pool = "adversarial"` is still visible in the case. *(Flagged to Track C: the runner should not pass `pool` to the system, or systems must be tested not to read it.)*
- **Documents.** Every document is rebuilt with `Document.build`, so its text, hash and ID are new. Every planted span of the source's other criteria is located again in the new text with `Document.span`. The rebuilt manifest must pass `policylens.verify.span.check_manifest`. The conservative-care criterion becomes `intended_status = "NOT_DOCUMENTED"` with nothing planted.
- **Gold labels.**
  - Gold labels for the copy are the source's gold labels, with every span located again and checked with `check_label`. The one change is the conservative-care label, which becomes `NOT_DOCUMENTED` with no evidence.
  - Labels come from people (D-007), so a person reads each copy in full and confirms it before it is committed. That person is recorded as the annotator, and the note says `derived from <source> by pt-missing-v1`.
  - **Where they live.** The copies' gold labels go to `data/gold/adversarial_dev.jsonl`, never into `data/gold/dev.jsonl`, because the eval scores each label pool only on its own pool's cases. *(Flagged to Track C: the runner needs an `--adversarial` label input.)*
  - **Copies of silver sources** have no gold labels to inherit. A person labels each of them in full, every criterion, following the guide, so all copies' labels are gold, recorded with that person as annotator. The labeler knows the case is a copy; the datasheet says so.
  - Gold labels for sources exist only from Phase 2 (B7.3). So Phase 1 builds the tool and the copies with their manifests, and the gold labels follow once the sources have them.

## The command, and when it runs

```bash
uv run python -m policylens.data.adversarial --tree data/criteria/criteria_tree.v1.json \
    --concept-map data/manifests/concept_map.v1.json --red-flags data/criteria/red_flags.v1.json
```

- **Input:** dev-test only, the cases and their generation records. Bundles are opened only for the drawn sources' patients.
- **The draw.** Eligible sources go gold first, then silver, each pool in the order of a seeded hash of the case ID (`--seed`, default `pt-missing-v1`). Copies are taken in that order until `--n` (default 10) pass.
- **The stand-in check.** Until the sources have gold labels, silver reads every leaf: the source must derive `AUTO_APPROVE`, and the copy `INSUFFICIENT_DOCUMENTATION` with only the conservative-care leaf missing. A source the tool refuses, or whose copy fails, is skipped and counted, never edited by hand.
- **Output:**
  - `data/cases/dev/adversarial.jsonl` (the copies);
  - `data/manifests/concept/adversarial.jsonl` (their generation records);
  - `data/manifests/pt_missing_sources.jsonl` (source, source pool, transform, lexicon version, seed and draw rank).

  All three are rewritten in full, sorted by copy ID. The command prints counts only, never case text.
- **When it runs** (Oct 31 plan):
  - **After G1's order rebuild and tree v1's freeze** (Phase 2 checkpoint). Copies inherit their source's order text, so a copy made before G1 would keep the old wording and the screen line.
  - **The gold check and the person's confirmation wait for the freeze of the rules and configurations** (experiment cards, README item 10), in Week 9, before dev-test is scored:
    - `derive.py` on the gold sources drops any copy whose source isn't `AUTO_APPROVE` through conservative care, and the next drawn source replaces it;
    - the Track B owner then reads each copy in full, confirms it, and labels the copies of silver sources.
  - **Nobody reads a copy before then.**
- **Nov 1 run** (tree v1, `concept_map.v1.json`, on the rebuilt dev-test):
  - 10 copies, none skipped by the checks. Which pool each source came from is in the side file only;
  - all three files written;
  - only the command's counts were read.

## Checks (tests, with `tmp_path` and fixture cases only)

- **No conservative care survives.** The test fails if any PT mention survives in a copy's notes, or in a rendered document of a conservative-care resource type (Procedure, CarePlan, MedicationRequest). Other rendered resources, such as a statin order, aren't scanned. The lexicon:
  - case-insensitive: `therap` (bare "therapy" included), `physiotherap`, `rehab`, `exercise`, `stretch`, `session(s)` (for "two sessions so far", `NM-CONS-11`);
  - `\bPT\b`, matched case-sensitively, except `PT/INR` (a prothrombin-time lab result);
  - medication: the NSAID and analgesic generic names in the module's README (ibuprofen, naproxen, meloxicam, celecoxib, acetaminophen), their brand names (Advil, Motrin, Aleve, Mobic, Celebrex, Tylenol), `NSAID` and `anti-inflammatory`;
  - care in general: `conservative`, `analgesic`, `HEP`, `physio`, `home program`, `activity modification`, pain or anti-inflammatory `medication`, `heating pad`, `menthol`, `liniment`, `stay active`, `bed rest`;
  - a decimal point ("7.5 mg") never ends a sentence.

  - **Exclusions,** which are never matched: statin, anticoagulation, radiation, chemo-, hormone or insulin therapy; "therapeutic"; "exercise tolerance"; "exercise stress test".

  The lexicon is a versioned constant built from the template catalog and the module's README. A test checks that the exclusions keep, for example, "continues statin therapy" and "exercise tolerance normal". A test checks it matches the CONS example of every `CONS` and `VD-` template in the catalog.
- **Spans.** Every span in the copy's manifest and gold labels satisfies `text[start:end] == quote` and passes stage 1 in the copy.
- **Nothing else changes.** Every criterion other than conservative care has the same status in the copy as in the source.
- **The outcome.** `eval/derive.py` on the copy's labels gives `INSUFFICIENT_DOCUMENTATION`, and the conservative-care leaf is the only `NOT_DOCUMENTED` leaf blocking the path.
- **Partition and pool.** The copy's partition equals its source's, and its pool is `adversarial`.
- **Holdout.** The tool reads only `data/cases/dev/` (through `policylens.config`). Its tests run on fixture cases in `tmp_path`, and the source list can never name a holdout case.
- **Determinism.** Running it twice gives byte-identical copies.
- **The command:**
  - a source without the order's imaging line or clinical question isn't eligible;
  - the draw puts gold first, is seeded, doesn't depend on file order, and never returns a validation, holdout or spare record;
  - silver's check passes a good copy and names a copy that still approves, and a source that doesn't;
  - copies stop at `--n`, and skips are counted;
  - the written files are sorted, byte-identical on a rerun, and keep provenance out of the case;
  - only the named patients' bundles are opened;
  - the command names dev-test paths only.
