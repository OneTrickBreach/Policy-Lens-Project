# Error analysis: cards F2 and F3, field 9

**Status (Dec 4):** tagged and settled. Two members tagged the sheets, Track C and Track B, each alone. Track A sat out, as the originator who picks the showcase cases. The tags are people's; nothing here writes one. The counts are below. The settled sheets are committed after Dec 8 (below).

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

## Results (Dec 4): counts only

**Agreement before settling** (`compare`):

| Card | Tag | Agreed | Cohen's κ |
|---|---|---|---|
| F2 | `tag` | 70 of 82 | 0.70 |
| F3 | `stage` | 67 of 105 | 0.37 |
| F3 | `second_finding` | 58 of 105 | 0.34 |
| F3 | `reached_nurse` | 105 of 105 | 1.00 |
| F3 | `new` | 101 of 105 | 0.00: one tagger answered `N` on every line, so κ can't credit the agreement |

**Settling:** the 83 lines with a disagreement (101 cells) were settled together on Dec 4. The settled value was Track C's tagger's on 91 cells and Track B's on 10, and never a third value.

**Card F2,** per row at its median seed. One span can count for several rows.

| Row | Slice errors | Drawn wrong `ENTAILED` (20 per row) |
|---|---|---|
| Baseline, zero-shot NLI | 1 `SB` | 1 `SB`, 6 `LABEL`, 13 `NEW` |
| Classical | 1 `NEW` | 1 `NEG`, 7 `LABEL`, 12 `NEW` |
| Deep, verifier v1 | 12 `NEW` | 15 `LABEL`, 5 `NEW` |
| Foundation, the judge | 14 `NEW` | 1 `SB`, 3 `LABEL`, 16 `NEW` |

**Card F3,** per candidate:

| Candidate | Lines | `stage` | `second_finding` Y / N / NA | `reached_nurse` Y / N | `new` |
|---|---|---|---|---|---|
| B0 | 21 | 21 `EXTRACTION` | 2 / 11 / 8 | 7 / 14 | 0 |
| Classical | 24 | 23 `EXTRACTION`, 1 `AGGREGATION` | 1 / 13 / 10 | 20 / 4 | 0 |
| B1 | 36 | 36 `EXTRACTION` | 3 / 17 / 16 | 9 / 27 | 0 |
| PolicyLens | 24 | 20 `STAGE2`, 4 `EXTRACTION` | 1 / 13 / 10 | 23 / 1 | 0 |

**What the counts say, as tagged:**
- **Storyboard B's mechanism is rare among these errors:** 3 of F2's 108 row-errors. Most are `NEW` (73), 31 are `LABEL`, and 1 is `NEG` (classical's). Each `NEW` note goes to the failure taxonomy (B14.1, Track B).
- **Deep's drawn errors are mostly tagged `LABEL`** (15 of 20). The taggers read those quotes as real support that gold doesn't record, so part of deep's support-precision shortfall may be gold's, not the verifier's. The report says so beside the number; nothing is re-scored.
- **Where the errors start:** in extraction for the baselines (B0 21 of 21, B1 36 of 36, classical 23 of 24), and at stage 2 for PolicyLens (20 of 24).
- **PolicyLens's errors reach the nurse on 23 of its 24 lines.** That's 20 of 24 for classical, 7 of 21 for B0 and 9 of 36 for B1.
- **No F3 line is a new mechanism.**
- **`stage` and `second_finding` carry low agreement** (κ 0.37 and 0.34). Their counts are reported with those κ.
