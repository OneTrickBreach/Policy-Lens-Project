# Walkthrough readiness tracker (Week 9)

The course's Modeling and Code Walkthrough asks whether someone outside the team can regenerate our baseline number from the repository alone. The instructor watches a team member clone the repository fresh and follow the README exactly. The team then walks the path from raw data to the logged number: environment, data version, split, leakage, baseline code, metric and results log. Every member must be able to explain code they didn't write.

- **Meeting:** Wed Nov 11, time to be confirmed. It's the last day of the instructor's window, so the slot is booked first (WA2). All three attend.
- **Targets:** the repository work by **Sat Nov 7**. Fresh-clone runs by Tracks A and B on **Sun Nov 8**, and anything they find fixed by **Tue Nov 10**.
- **Due after the meeting:** within 24 hours, the agreed fixes are committed, and `WALKTHROUGH.md` lists each fix with its commit (WT4).
- **Same week:** the holdout freeze (B9.3: stamped Nov 7, PR #20) and holdout read 1 (run Nov 7–8, results in PR #26). The ethics and impact deliverable (E9.1) moves to a later week, since the course hasn't handed it out yet.
- **How to use this file:** when you finish an item, set its status to `done` with the commit that did it, in your next push.
- **IDs:** items are prefixed W (WA, WB, WC, WT) so they don't collide with the criterion IDs (C1–C15) or the baselines (B0, B1).

## Where we stand

**Nov 9.** The team dry-ran the meeting on Nov 9. Track C's items are done (below), WC12 included: the gold settle landed (PR #32), so the README's one command rebuilds B0, B1 and the pipeline on validation's 40 silver cases and its 40 gold cases, from the committed files, in under 10 seconds with no GPU and no key, and matches every logged decision and number. Linux CI matches it bit for bit (CI run 41755408680). Every readiness item is done: WA1 to WA6, WB1 to WB6, WC1 to WC13, and WT1 to WT3. The instructor has read access, a fresh clone restores the policy page, and the scrub check is clean. PLAN's status is merged (WC11, PR #13).

**Nov 11.** The walkthrough took place with all three of us, and the instructor asked for no fixes. WT4 is done, and so is every item in this tracker.

### The cold run that started this (Nov 3, main `cceb21b`)

A fresh clone of `main`, following the README:
- **Worked:**
  - `uv sync --locked` installs Python 3.12 and the locked packages, with no GPU packages.
  - `uv run pytest -m "not slow"` (what CI runs) passes 1,478 tests in 33 s. The README's plain `uv run pytest` also collects the 7 slow tests, which need the GPU models or the network.
  - The replayed eval gate (`scripts/fast_gate.py check`) reproduces the pipeline's three gated numbers in about a second, with no GPU and no key.
  - No OpenRouter key pattern appears in the history of any branch we hold. The largest file is 1.4 MB. Other token types and GitHub's PR refs are checked in WA5.
- **Failed or missing:**
  - **No baseline command.** The README states none, and its status line still says "no code yet" (Oct 12).
  - **The logged baselines can't be rebuilt from a fresh clone.**
    - B0 and B1's logged runs read case subsets from the git-ignored `.cache/` folder.
    - The runner refuses labels for cases outside `--cases`, so the committed files can't be passed instead.
    - The current runs (B0's and B1's `-part2`, the pipeline's `-advisory`) share their case and label hashes. But `evals/results/` holds 26 run folders, and nothing says which ones are current.
  - **Windows clones into deep folders fail.** On Windows, cloning into a folder whose path is longer than about 120 characters fails with "Filename too long": the replay recording's file paths are 139 characters.
  - **The policy page can't be restored from a fresh clone.** The page is git-ignored and pinned by hash. CMS's page bytes changed after Oct 29 while the policy text didn't (D-038), and the fetch refuses unless the old page is already on disk.
  - **Nothing checks the data version during a run,** and no single file lists every committed data file's hash.
  - **Not recorded per run:** seeds, Python version, OS and hardware.
  - **Rerunning doesn't work yet.** The runner refuses an existing run folder, and the first run's new folder marks the second run `git_dirty`.
  - **Confidence-interval bounds differ in the 16th digit across machines.** PR #12's `evals/suites/fast/baseline.json` and the same file rebuilt on the Track C machine differ this way. The likely cause is z from `NormalDist().inv_cdf` (`policylens/eval/wilson.py`).
  - **The leakage risks are scattered** across the datasheet and several decision records, with no single page.
  - **Gold-scored baselines wait for the gold settle,** because `derive.resolve` refuses round 1's unsettled disagreements.

## The handout's checklist

| Checklist item | Now | Closed by |
|---|---|---|
| Instructor has read access to the repository | yes (Nov 9) | WA2, WT1 |
| README states one command that runs the baseline on the smoke-test subset | yes: `uv run python scripts/reproduce.py` | WC1, WC10 |
| Environment is a committed file | yes: `pyproject.toml`, `uv.lock`, `.python-version`. Every run records Python, OS, machine and the `uv.lock` hash; the command checks the Python version | WC1 (records and checks them on every run) |
| Seeds are set in code that runs every time | yes: `repro.seed_everything` at the start of every run, recorded in `config.json`; every random draw that can change a result has its own seeded generator | WC3 |
| Data version recorded: source, retrieval date, file hashes | yes: `data/data_version.json`, checked in CI and by the command. A fresh clone restores the policy page when its policy text hashes to the pin (D-052) | WC4, WB3, WA3 |
| Split definition committed | yes: `data/splits/assignment.v1.json`, made by `assign` in `policylens/data/splits.py` (seeded, patient-level); the command checks every smoke-subset case against it | WC1 (checked during the run) |
| Baseline result logged with commit, config and data hash | yes: silver `evals/results/2026-11-05-*-validation-silver-nov3-silver` and gold `evals/results/2026-11-09-*-validation-gold`, from committed files, on clean trees; B1's and the pipeline's name the recording they replayed | WC2, WC12 |
| Smoke subset runs in under 5 min with no GPU and no credentials | yes: all three systems on both suites (silver, then gold) in about 10 s on a laptop, from a fresh clone | WC1, WC7, WC12 |
| No secrets, credentials or restricted data in the repository or its history | yes: the scrub check (`scripts/scrub_check.py`, Nov 9) finds none in any branch, tag or PR ref | WA5 |
| A teammate who didn't write the pipeline cloned fresh and ran the README command | yes, both: Track B `Reproduced` on macOS in about 10 minutes (WB6), Track A on Windows 11 in about 2 (WA6) | WA6, WB6 |

## Track C (models and evaluation)

In build order: the one command (WC1) needs WC2 to WC7, so they come first.

| # | What | Due | Status |
|---|---|---|---|
| WC2 | **Baselines from committed inputs:** the runner takes a pool's cases from the committed split files, so no `.cache/` subset is needed. The test that refuses labels from the wrong pool still passes. Then B0, B1 and the pipeline are re-logged on validation's silver pool, all three on the same case and label files, and their hashes are checked equal | Thu Nov 5 | done: `c891d63` (`--pool`); the runs at `7f52078`, clean, logged by `--log`. The command compares each with the current inputs, so the three share their case and label hashes |
| WC3 | **Seeds:** one place sets them at the start of every run, and `config.json` records them | Thu Nov 5 | done: `c891d63` |
| WC4 | **Data version check:** `data/data_version.json` gives each committed data file's SHA-256, source and date, and a check runs in WC1 and CI. Holdout paths are never read: they're covered by `data/splits/holdout_hashes.v1.json` and the freeze record (D-008). Track B owns the file (WB3), and Track C owns the check | Fri Nov 6 | done: `b87c574` |
| WC5 | **Shorter recording paths:** only the recording's layout changes, not the live cache's. The files are moved with `git mv` in one commit, and the gate must still give identical numbers. A Windows clone then works in folders up to about 150 characters (the virtual environment's own paths reach about 105) | Fri Nov 6 | done: `c647617` (139 → 74 characters; the gate's numbers unchanged) |
| WC6 | **Identical results on every machine:** fix z at its source (`wilson.py`), so a rerun anywhere writes the same bytes. Stored results aren't rounded or rewritten | Fri Nov 6 | done: `edf4bed` (z one unit in the last place apart on two machines; Linux CI now matches bit for bit) |
| WC7 | **B1 and the pipeline replayable on the smoke subset:** record their model outputs for validation's silver pool, so both run with no GPU and no key | Fri Nov 6 | done: `669eac5` (no API call: every answer came from the cache) |
| WC1 | **One command:** `uv run python scripts/reproduce.py`. It's a CI step, and it runs in under a minute with no GPU and no key. It:<ul><li>checks the Python version, the data version (WC4) and the split, and records Python, OS, machine and the `uv.lock` hash;</li><li>runs B0 as it is, and B1 and the pipeline from their recording, all on validation's silver pool;</li><li>writes to a git-ignored folder, so a second run works;</li><li>compares each run with its logged run: inputs, models, prompts, recording, `uv.lock`, every decision and every number but the timing;</li><li>with `--log`, logs new runs (clean tree only) and rewrites the README's table and the results index, which a test holds to them.</li></ul> | Fri Nov 6 | done: `4d5ba26`, `efa842f`, `7f52078` (a few seconds; CI runs it, e.g. run 41755408680) |
| WC13 | **`docs/leakage.md`, linked from the README:** each place where test information could reach training or tuning, with its guard and the test or record that shows it. It covers: validation as the tuning set (B0's rules were revised on it, so its numbers are optimistic); D-028; D-033; D-042; the per-partition templates and wording banks (D-034, the disjointness check); the patient-level split; and the holdout guards (the hook, the runner's `refuse_holdout`, the read-1 loader). Track B checks it against the datasheet | Fri Nov 6 | done: `536a2b6`, with D-033's effect on B0 added in `7f52078`; Track B to check it against the datasheet |
| WC8 | **`docs/reproducing.md`:** raw data to logged number, with the file and function for each step: environment, data loading and versions, split, baseline code, metrics, results log. Tracks A and B check their steps | Sat Nov 7 | done: `669eac5`; Tracks A and B to check their steps |
| WC9 | **Housekeeping:** `docs/README.md`, a map of the docs (start here, contracts, decisions, specs), and `evals/results/README.md`. The results index names the one current set of B0, B1 and pipeline runs (same cases, same labels) and marks superseded runs. No result is deleted. Also delete Track C's merged branches; `labels/*`, `audit/*` and open PR branches stay | Sat Nov 7 | done: `34bae1b`. No Track C branch is merged and stale: `track-c` lives on, `c/C9.4-…` is PR #11 |
| WC10 | **README rewrite** (Tracks A and B review). It covers:<ul><li>current status;</li><li>what the baseline and the metric are, and the current numbers with their run folders;</li><li>setup: installing uv (the version CI pins, 0.8.13); that `uv sync --locked` needs the network; that `.env` isn't needed for the command; that Windows needs a short clone path or `core.longpaths`;</li><li>the one command and what it prints, with `uv run pytest -m "not slow"` as in CI;</li><li>where the data, split, results and leakage page live;</li><li>data sources and their terms (Synthea, the CMS LCD and its CPT notice, the model licenses);</li><li>a repo map, with the four `scripts/*_smoke.py` model checks listed as what they are.</li></ul> | Sat Nov 7 | done: `34bae1b`; Tracks A and B to review |
| WC11 | **PLAN.md:** add this walkthrough as task E9.3 and refresh the status line ("Oct 21 … no code yet"), in one PLAN PR all three approve | Sat Nov 7 | done: PR #13 merged Nov 7 (`1121a70`), all three approving |
| WC12 | **Gold baselines,** once the gold settle lands (WT2): re-log B0, B1 and the pipeline on validation's gold pool, and update WC1's expected numbers | Mon Nov 9 | done: a second suite, `evals/suites/reproduce_gold.json`, with its own recording (`evals/suites/repro-gold/`, `9ffd6be`); the runs `2026-11-09-*-validation-gold` at `13cde10`, clean (`c14dbf6`). The command checks silver, then gold. The recorder now gives a repeated model input its first answer, so a live run and its replay agree |

## Track B (data and labels)

| # | What | Due | Status |
|---|---|---|---|
| WB1 | **Merge PR #12** (silver update and round 2a) once Track A has reviewed it. Main now checks the data version and the logged baselines, so first merge main into the branch, then:<ul><li>`uv run python scripts/data_version.py write`, and commit;</li><li>`uv run python scripts/reproduce.py --log --suffix -nov3-silver`, and commit everything it changed. This logs B0, B1 and the pipeline on the updated silver, and rewrites the README's table and the results index. No GPU or key is needed.</li></ul>CI then passes. Track C can run these instead if you prefer | Wed Nov 4 | done: PR #12 merged Nov 5; main's CI was red until PR #14 (the data version and the baselines on the Nov 3 silver) merged as `da9c3f4` |
| WB2 | Send the gold settle sheets (WT2) | Wed Nov 4 | done: sent Nov 4 (4 status disagreements, 179 span differences) |
| WB3 | Review `data/data_version.json` (WC4): each file's source and date. Update it in any later PR that changes data, so CI's check stays green | Sat Nov 7 | done: PR #19 (`b116bbb`). Every file has its source and date, `data/README.md` has its own source, and each external pin has its date (the jar Oct 30, the local models Oct 28, the OpenRouter roles pinned Nov 2) |
| WB4 | **`data/README.md`:** what each folder holds and where it comes from: the Synthea seed and run, the note generator, the silver rules, the hand labels. Say what is committed or git-ignored, how to get each file back, and how the holdout is held: hashes until the freeze, then the files themselves (D-031) | Sat Nov 7 | done: PR #19 (`b116bbb`), [`data/README.md`](../data/README.md) |
| WB5 | **Housekeeping:** delete the merged `b/phase-0` branch, decide on the unmerged `b/B6.4-first-20-cases` (Oct 30), and bring Track B's spec status lines and the datasheet up to date | Sat Nov 7 | done: PR #19 (`b116bbb`). Each of the 15 Track B specs has a status line; `b/B6.4-first-20-cases` was deleted (replaced by the 280 dev cases), and `b/phase-0` was already gone |
| WB6 | **Fresh clone on your own laptop, running the README command (WC1).** Record your OS, the commit, the minutes it took, and any step the README doesn't state, in the "Fresh-clone runs" table below | Sun Nov 8 | done: Nov 8, `1c6f6f8`, `Reproduced` in about 10 minutes (table below). Its two README fixes (the status box, and the holdout no longer listed as git-ignored) are in the same PR |

## Track A (policy and serving)

| # | What | Due | Status |
|---|---|---|---|
| WA1 | Review PR #12 | Wed Nov 4 | done: Track A approved PR #12 (Nov 4), with two regex fixes for Track B before the holdout freeze |
| WA2 | **Logistics, as the originator:** book the Nov 11 slot, and ask for the instructor's GitHub username. Confirm that adding them as a read-only collaborator is covered by the NDA. §3 "Access" lets the instructor see the confidential material for grading, while §3 "Storage" names the three of us as the repository's only collaborators. The repository stays private until Week 14 (NDA item C3, §5) | Wed Nov 4 | done: the slot is Nov 11, and the instructor's username came on Nov 9 (kept out of the repository). The NDA change is Amendment 1 (#21): the instructor and teaching assistants as read-only collaborators, for grading, recorded as D-049 (PR #27). Amendment 2 (#22, scoping condition 3) waits on the instructor's approval and doesn't block access |
| WA3 | **The policy page from a fresh clone:** record the policy text's full SHA-256 with the pin, and let the fetch accept a page whose policy text matches when the old page isn't on disk. Update D-038 to match. Adding a field to `PolicyManifest` is a schema change: its own `schema/` PR, reviewed by Track C | Fri Nov 6 | done: PR #34 (`f2208fe`, D-052), reviewed by Track C |
| WA4 | **Housekeeping:** `web/README.md` and Track A's specs (`criteria`, `ingest`) say what is built and what is planned | Sat Nov 7 | done: PR #36 (`702c920`): status lines in `docs/specs/criteria.md`, `ingest.md` and `web/README.md`, and the new `docs/specs/pas.md` |
| WA5 | **The policy steward's scrub check, early:** no commercial guideline, ACR or AMA CPT text anywhere in the repository or its history. Also no token of any kind (OpenRouter, Hugging Face, GitHub) in any branch or PR ref (D-014, D-020, NDA C4 and C5) | Sat Nov 7 | done: PR #36 (`702c920`): `scripts/scrub_check.py` over 72 refs, all 27 PR refs included: no token, no `.env`, no CPT notice, ACR table or commercial guideline text. Seven files listed for a person to look at, all fine |
| WA6 | **Fresh clone on your own laptop, running the README command (WC1).** Record your OS, the commit, the minutes it took, and any step the README doesn't state, in the "Fresh-clone runs" table below | Sun Nov 8 | done: Nov 9, `2500c25`, `Reproduced` on Windows 11 in about 2 minutes (table below) |

## The whole team

| # | What | Owner | Due | Status |
|---|---|---|---|---|
| WT1 | Give the instructor read access, once WA2 has the username and the NDA answer | Track C (repository owner) | Mon Nov 9 | done: Nov 9, read-only, under Amendment 1 (D-049) |
| WT2 | **Gold settle:** settle round 1's disagreements, so gold-scored numbers can be computed (WC12). Its PR also rewrites the gate's baseline and updates the data version file, in the same change. If it isn't done in time, the walkthrough's number is silver validation's, and the gate is shown as a regression check | all three | Fri Nov 6 | done: Part B imported in PR #32 (`0a69460`, Nov 9), so dev gold has no status disagreements or span differences left. Part A's 4 status disagreements are settled unanimously (Nov 6) and adjudicated in PR #16. For Part B's 179 span differences, Track B proposes C2, C6 and C9, and Track A the rest; each change needs the other two's OK. Track C OK'd Track A's 72 rows outside C13 with no change (Nov 9). Track A resent its 26 C13 rows on Nov 9 (each keeps Track B's spans, at Track B's request), which Track C OK'd too |
| WT3 | **Who leads which part** (the handout ties each part to the record its member owned in Week 8). Proposed: Member 1, the environment: Track A. Member 2, the data and model version: Track B. Member 3, the baseline run: Track C | all three | Wed Nov 4 | done: agreed by all three (Track B confirmed Nov 7) |
| WT4 | **After the meeting:** one of us writes down each agreed fix as it is agreed. Then we commit the fixes and write `WALKTHROUGH.md` (each fix with its commit), tag `walkthrough-v1`, and send the repository link and the tag within 24 hours | all three | Thu Nov 12 | done: the meeting (Nov 11, main `87d4a46`) went through with no fixes requested, so there was nothing to commit, and the submission was sent |

## Fresh-clone runs

| Who | Date | OS | Commit | Minutes | Steps the README didn't state |
|---|---|---|---|---|---|
| Track C (Nov 3, before the fixes) | Nov 3 | Windows 11 | `cceb21b` | — | no baseline command; a deep clone folder fails on long paths |
| Track C (Nov 4, after the fixes; the author, so it doesn't count for WA6 and WB6) | Nov 4 | Windows 11, a 123-character folder, no torch, no `.env` | `fc64405` | under 1 (clone, `uv sync --locked` from a warm uv cache, the command: 12 s) | none: `Reproduced`, and 1,497 tests pass |
| Track C (Nov 9, after WC12, WA3 to WA5; the author again) | Nov 9 | Windows 11, no torch, no `.env` | `9331dbd` | under 1 (clone to `Reproduced`: 19 s, both suites) | none: `Reproduced` twice; 1,607 tests pass in 34 s; after deleting two `data/` folders, `git checkout -- data` and `data_version.py check` bring back all 58 files; `uv run python -m policylens.ingest.lcd` restores the policy page with git unchanged |
| Track A | Nov 9, 15:23 | Windows 11 (AMD64), Python 3.12.16 | `2500c25` | about 2 (clone, `uv sync --locked`, the command: 9 s) | none (uv was already installed): `Reproduced` |
| Track B | Nov 8, 19:34–19:44 PST | macOS 15.6 (Darwin 24.6.0, arm64), Python 3.12.16 | `1c6f6f8` | about 10 (clone, `uv sync --locked`, the command: 6 s) | none (uv was already installed): `Reproduced`. README fixes: the status box still said Nov 4 with the freeze and read 1 to come, and the Data section still listed the holdout as git-ignored (committed since the freeze, D-031) |
