# Dev-test exposure check (D-042)

**Status (Nov 7):** Built (D-042). The Nov 2 baseline is clean. Each row owner runs it on their frozen files at the row freeze (from Nov 17), before dev-test is scored.

`policylens/labels/exposure.py` checks whether a row's frozen files carry a phrase that only the dev-test charts read before the row freeze contain.

```bash
uv run python -m policylens.labels.exposure [--targets <path> ...] [--exclude <path> ...] [--n 5]
```

## Why

Round 1 dealt 20 dev-test gold cases as singles before any row was frozen (D-042). Each labeler read 5 or 10 dev-test charts. The experiment cards ("By people") ask row owners to freeze before that. A leak would be a rule, word list, prompt or few-shot example that holds a phrasing seen only in those charts.

## What it does

- **Exposed charts:** round 1's dev-test singles, from `labeling_batches.v1.json`, each with its reader.
- **Exposed-only phrases:** every run of `--n` words (default 5, lowercased, letters and digits only) in an exposed chart that occurs in no reference text. The reference texts are:
  - every train and validation chart;
  - the criteria tree v1, its source, and rubric v1, which rows may quote freely.
- **Targets:** text files under `--targets`, by default `policylens/`. It leaves out:
  - `policylens/data/`: the generator holds each partition's templates and wording banks by design;
  - `policylens/labels/`: the labeling tools hold no rule;
  - caches and non-text files.
- **Hits:** each target line where an exposed-only phrase starts, with how many exposed cases hold it and who read them.
  - **The report never prints the phrase,** so it repeats no dev-test text. The reviewer opens the target line, which is the row's own text.
- **Exit status:** 1 when there is a hit, 0 when there is none.

## When it runs

- **At the row freeze, before dev-test is scored.** Each row owner runs it on their frozen files. A person from another track reads each hit and judges it. A leak is removed and the row re-frozen.
- **Rows outside `policylens/`** (a prompt file, a word list under `evals/`) are passed with `--targets`.
- **Nov 2 baseline:** 2,370 exposed-only phrases, and no hit in the 60 default target files. As a positive control, scanning `policylens/data/` hits the dev-test order wordings, as it should.

## What it doesn't do

- **It doesn't prove there was no leak.** A paraphrase or a single word gets past it. With five-word phrases it catches copied wording, which is the likeliest kind.
- **Holdout:** never read. A target under `data/cases/holdout/`, or named like a holdout file, is refused. A file like that met while walking a directory is skipped unread (D-008).

## Tests

On synthetic text:
- words are lowercased, with their line numbers;
- exposed-only phrases are those no reference text holds;
- the exposed charts are round 1's dev-test singles, with their readers;
- a target holding a phrase is a hit at the line where the phrase starts, reported once, and the report holds no phrase;
- excluded trees, caches and non-text files are skipped;
- a guarded target is refused, and a guarded file is skipped.
