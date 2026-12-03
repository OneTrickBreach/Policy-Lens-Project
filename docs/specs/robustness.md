# Robustness probes (A12.1, Track A)

**Status (Dec 1):** built. The probes are `policylens/text/probes.py`, on an offset map in `policylens/text/edits.py`, with `scripts/robustness_probes.py` to make the files and compare the runs (D-063). On Dec 1 every gold and silver label span of validation was carried under all four probes, and B0's arms were logged (below). The pipeline's five silver arms (the four probes and the resample arm) ran on Track C's GPU on Dec 2. They are committed through Track C, and this spec's pipeline section follows them.

PLAN.md §12 asks for "robustness probes (reformatted notes, typos, reordered sections)". The question is whether a change in how a note is written, not in what it says, changes the decision.

## The probes

Each probe changes every clinical note of a case (visit, prior visit, PT progress note), seeded per note. The imaging order and the rendered record are written by code, as forms, so no probe touches them.

| Probe | What changes | What never changes |
|---|---|---|
| `null-v1` | One newline at the end of each note | Every word, line and offset |
| `typos-v1` | About 1 word in 20 of five letters or more gets one typo: two letters swapped, one dropped, one doubled, or one replaced by a neighboring key | First and last letters, digits (dates, doses, durations), shorter words |
| `reformat-v1` | A header on its own line goes inline ("Medications: ..."), an inline one goes on its own line; a list section's items join with "; "; blank lines between sections close up | Every word, in order |
| `reorder-v1` | The sections in a seeded shuffle, a title line kept first | Every section's text |

**Extraction samples three times per case:** sample 0 at the model's default temperature with no seed, and samples 1 and 2 at 0.7 with seeds 1 and 2 (`extract/spans.py`). So any arm that makes new calls also resamples, and a flip can come from sampling alone. Two arms measure that noise floor:
- **`null-v1`.** Chunks are trimmed of whitespace (`retrieval/chunk.py`), so its prompts are the logged run's, word for word. But the LLM cache key includes every document's hash (`llm/cache.py`), so every call is made fresh. For the pipeline it is a draw of the noise floor, and a flip under it is sampling, not a bug. Track C checked the live arm on Dec 1: its requests matched the logged run's in every field but the document hashes.
- **The resample arm:** the unchanged validation cases with no cached answer. `compare` refuses it unless its trace shows every call made fresh. Track C runs it with the LLM cache moved aside for that one run, then put back.

**For B0**, which calls no model, `null-v1` is the harness check: it must reproduce the logged run exactly, and it does (below).

A probe's flips are read against the two noise draws: only flips well beyond theirs are the probe's.

## What stays fixed

- **Validation only:** 80 cases, 40 gold and 40 silver. Dev-test is the out-of-sample measure and the holdout is never read (D-008), so neither is probed. `make` refuses any other case file.
- **The labels come along.** Each label's statuses stay as they were, and each span in a changed note is carried by the note's offset map (D-016). A span whose first or last character was edited, or whose text would be split or take in other text, is refused by its IDs and offsets, never guessed at. A typo inside a quote changes the quote: the carried span quotes the new text.
- **The files aren't committed.** `make` writes `.cache/probes/<probe>/` (git-ignored): `validation.jsonl`, `gold.jsonl`, `silver.jsonl` and `PROBE.json`, the same byte for byte on every run. Each run records their hashes, and `compare` makes them again and checks.
- **Nothing is tuned on the results.** They describe; no claim is pre-registered on them.

## Running it

```bash
uv run python scripts/robustness_probes.py make
# B0, on any machine, seconds per arm (for gold: --pool gold --gold .cache/probes/<probe>/gold.jsonl --unblinded ishan)
uv run python scripts/run_eval.py b0 --tree data/criteria/criteria_tree.v1.json \
    --cases .cache/probes/typos-v1/validation.jsonl --pool silver \
    --silver .cache/probes/typos-v1/silver.jsonl --red-flags-file data/criteria/red_flags.v1.json \
    --rules policylens/baselines/rules/b0_rules.v2.json --name b0-validation-silver-typos-v1
# PolicyLens, on the Track C machine
uv run python scripts/run_eval.py pipeline --tree data/criteria/criteria_tree.v1.json \
    --cases .cache/probes/typos-v1/validation.jsonl --pool silver \
    --silver .cache/probes/typos-v1/silver.jsonl --red-flags-file data/criteria/red_flags.v1.json \
    --name pipeline-validation-silver-typos-v1 --yes
# then, once every arm is logged
uv run python scripts/robustness_probes.py compare \
    --logged evals/results/2026-11-19-pipeline-validation-silver-d059 \
    --arm evals/results/<date>-pipeline-validation-silver-null-v1 --arm ... \
    --name robustness-pipeline-validation-silver
```

**Logging several arms clean.** A run records `git_dirty` from `git status`, which counts the previous arm's new, untracked folder. So, as `reproduce.py --log` does:
1. write every arm with `--out .cache/probe-runs` (git-ignored);
2. move the folders into `evals/results/`;
3. run `compare`, which records the arms where they now are. Its own `git_dirty` counts tracked files only, since the arms' new folders are its inputs, hashed;
4. commit them all together.

**The logged runs to compare against** (each on today's validation cases and tree):

| System | Silver | Gold |
|---|---|---|
| PolicyLens | `2026-11-19-pipeline-validation-silver-d059` | `2026-11-21-pipeline-validation-gold-r2b` |
| B0 | `2026-11-19-b0-validation-silver-d059` | `2026-11-21-b0-validation-gold-r2b` |

**The pipeline's cost.** Every arm makes fresh calls, the null and resample arms included: about 3 free extraction calls per case, so about 120 for the 40 silver cases. The five arms are about 600 calls. At C11.1's 63 s per uncached case that is about 45 minutes an arm, and at the free model's slower pace on Dec 1 (about a call a minute) about 2 hours. The group should hear about a bulk run first (`run_eval.py`). The gold pool's 40 cases would double it.

## What `compare` reports

**Its checks, before anything is scored:**
- every run is clean (`git_dirty` false);
- the logged run ran on today's validation cases and tree;
- each arm has the logged run's system, tree, models, prompts, red flags, annotators, pools, plugin and other inputs (B0's rules, say);
- a probe arm ran on exactly the files `make` writes;
- a resample arm made every extraction call fresh.

**Scoring:** the logged decisions on today's labels, and each arm's on its carried labels, both through the runner's own `score()`. So a label file changed since the logged run (the gold file after round 2b) changes neither side.

**Per arm and pool:**
- outcome flips, with their moves (e.g. `ESCALATE -> AUTO_APPROVE`), and approvals gained and lost;
- criterion-status flips, overall and by criterion;
- the full metric block beside the logged run's: false approvals, span validity, support precision, evidence recall and the rest;
- extraction calls made and cached, from the trace.

It writes `evals/results/<date>-<name>/` (`config.json`, `metrics.json`).

## The probe files (Dec 1)

| Probe | Notes changed | Edits | Gold spans carried (quote changed) | Silver spans carried (quote changed) |
|---|---|---|---|---|
| `null-v1` | 153 of 153 | 153 newlines | 869 (0) | 251 (0) |
| `typos-v1` | 130 | 420 typos in 8,897 eligible words (swap 92, drop 113, double 95, neighbor 120) | 805 (280) | 240 (68) |
| `reformat-v1` | 153 | 295 headers inlined, 470 split, 38 lists joined, 661 blank lines closed | 869 (114) | 251 (1) |
| `reorder-v1` | 131 | 649 sections moved | 859 (0) | 246 (0) |

The spans counted are those in a changed note, every labeler's included. None was refused.

## B0 (Dec 1, logged)

`evals/results/2026-12-01-robustness-b0-validation-{silver,gold}`, at `7442feb`, clean, against `2026-11-19-b0-validation-silver-d059` and `2026-11-21-b0-validation-gold-r2b`:

| Pool | Probe | Outcome flips | Status flips | Approvals gained, lost | False approvals |
|---|---|---|---|---|---|
| silver | null, reformat, reorder | 0/40 | 0/400 | 0, 0 | 0/10, as logged |
| silver | typos | 2/40 | 8/400 (C2 4, C6 2, C9 1, C15 1) | 1, 1 | 1/10 (logged: 0/10) |
| gold | null, reformat, reorder | 0/40 | 0/400 | 0, 0 | 0, as logged |
| gold | typos | 3/40 | 8/400 (C5 3, C6 3, C2 2) | 1, 2 | 0/6 (logged: 0/7) |

- **The harness adds nothing:** for B0, which samples nothing, the null arm reproduces both logged runs.
- **Layout doesn't move a keyword matcher,** since it reads words, not lines.
- **Typos do.** On silver, B0's one new approval is false. Most of the status flips are on the red-flag leaves (C5, C6) and on conservative care (C2), whose cue words a typo hides.

## Tests

- **`tests/text/test_edits.py`:** kept text maps to the same quote; an edit inside a span keeps it whole; a span is refused when an end is edited, its halves are swapped, or other text is moved inside it; pieces must fit and never keep a character twice; a property test that every kept character, and every span inside one piece, maps exactly.
- **`tests/text/test_probes.py`** (hand-written notes only):
  - typos keep first and last letters, digits and short words;
  - the same key gives the same edit;
  - reformat changes layout only, and reorder moves whole sections with a title first;
  - only clinical notes change, and the case names its probe;
  - an unknown note source is refused;
  - labels are carried with their statuses and quote their new text;
  - an uncarriable span is refused by its IDs only, as is a label that doesn't quote its document.
- **`tests/text/test_robustness_script.py`:** `make` writes the same files every time, from validation only; flips count outcomes, statuses and approvals; `compare` refuses an arm with another system, another input, other probe files, a dirty tree, or a logged run on other cases, and a resample arm with a cached call.

## Not here

- **Other kinds of change:** fragmented records, faxes and OCR, abbreviations and synonyms, another writer's style, a note that says less. The adversarial pool (B10.1) covers missing records.
- **Dev-test, the holdout and the adversarial pool.**
- **The stage-2 mode.** The arms run the logged run's mode (gating, D-056). Read 2's primary mode is advisory, under which nothing approves (D-047).
