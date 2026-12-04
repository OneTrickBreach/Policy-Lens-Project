# Error analysis: cards F2 and F3, field 9

**Status (Dec 4):** the sheets are built. Two members tag them: Track C and Track B. Track A sits out, as the originator who picks the showcase cases. The tags are people's; nothing here writes one.

`scripts/error_analysis.py` builds the sheets from committed dev-test runs, compares two taggers' sheets, and counts the settled tags. Dev-test only, never the holdout (D-008).

## What gets tagged

| Card | Errors, as field 9 names them | Count | Tags |
|---|---|---|---|
| F2, stage 2's four rows on gold dev-test (`2026-11-23-f2-dev-test`), each at its median seed by slice catch rate (deep's is s20261032, not the deployed verifier's s20261030, as B11.1 also reads it) | every slice error (a planted near-miss judged `ENTAILED`; label errors are left out, as the catch rate leaves them out), and 20 drawn wrong `ENTAILED` verdicts among the pipeline spans per row (the onset check's verdicts are the code's, so they aren't drawn) | 1, 1, 12 and 14 slice errors (baseline, classical, deep, foundation) and 20 drawn each: 82 distinct spans | `tag`: `SB` (Storyboard B's mechanism), `NEG` (negation scope), `LABEL` (label error), `NEW` (with a note) |
| F3, the four systems on dev-test, gold and silver, each as its one logged run (D-064's runs) | every slice misroute, every false approval, and 20 drawn false holds per candidate | misroutes 13, 14, 20, 14; false approvals 1, 2, 10, 0; false holds 14, 14, 13, 16 (dev-test has 16 approvable cases, so these are all of them): 105 (candidate, case) lines | `stage` (`RETRIEVAL`, `EXTRACTION`, `STAGE2`, `AGGREGATION`, `DATA`), `second_finding` and `reached_nurse` (`Y`, `N`, `NA`), `new` (`Y`, `N`) |

- **F2's sheet has one line per span.** A span several rows got wrong is tagged once, and `key-F2.json` maps it back to the rows. The sheet doesn't say which rows erred, so the tag can't follow the row.
- **F3's sheet has one line per (candidate, case).** The stage depends on the architecture, so the candidate is shown. Each line gives the outcome and the label's, the records list, the compound negation planted on a red-flag leaf, and every leaf whose status differs from the label's, with both sides' quotes.
- **The draws are fixed** (`random.Random("20261030:<card>:<row>")`), so every machine draws the same items.

## Running it

```powershell
uv run python scripts/error_analysis.py export --tagger ishan --tagger deva --out coursework\slice-tagging
# each tagger fills <name>-F2.csv and <name>-F3.csv alone, then:
uv run python scripts/error_analysis.py compare --card F2 coursework\slice-tagging\ishan-F2.csv coursework\slice-tagging\deva-F2.csv
uv run python scripts/error_analysis.py report --card F2 coursework\slice-tagging\settle-F2.csv
```

- **`compare`** refuses a sheet with an empty or unknown tag, or a `NEW` without a note. It prints the agreement and Cohen's κ per tag column. It writes `settle-<card>.csv`, with both taggers' tags side by side and the agreed ones filled in.
- **The two taggers settle the blanks together.** Then `report` gives the tag counts per row (F2) or candidate (F3). It refuses while any line is unsettled.
- **Each new mechanism** becomes a failure-taxonomy entry (B14.1). The counts go in the report beside cards F2 and F3.

The sheets hold dev-test chart text, so they're shared only between the two taggers, never in the team chat.
- **`export` refuses a folder inside the repository that git doesn't ignore** (`git check-ignore`), so sheets can't be committed by accident. Use `coursework/`.
- **The settled sheets are committed only after the Dec 8 showcase** (Track A's review). They list, case by case, where each system went wrong on dev-test, and the originator picks the showcase's dev cases blind (specification §7). The counts can be committed before.
