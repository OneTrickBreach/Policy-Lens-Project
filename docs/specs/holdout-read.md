# Running a holdout read (C9.4)

PLAN.md §11.3 and D-008. This page is the evaluation steward's runbook: Track C runs each read by hand, in their own terminal, never from Claude Code. The code is `policylens/eval/holdout.py`; the script is `scripts/holdout_read.py`.

## What the loader refuses

It opens nothing unless all five hold, and each refusal comes before any holdout file is read:
1. **The read is named twice:** on the command line, and as `POLICYLENS_HOLDOUT_READ` in the steward's shell.
2. **Not inside Claude Code:** a shell carrying `CLAUDECODE` is refused.
3. **The read is pre-registered:** `evals/preregistration/<read>.md` is merged, and its Status line no longer says Draft.
4. **The working tree is clean,** so the commit in the log is the code that ran.
5. **Each file is the frozen one:** its SHA-256 matches Track B's freeze record, `data/splits/holdout_hashes.v1.json` (B9.3).

Every file opened appends a line to `evals/holdout_reads.log`: the time, the read, the file, its hash and the commit.

## Before read #1 (by Nov 10)

- [ ] **Track B froze the holdouts (B9.3).** The freeze record lists the gold holdout labels too, once B9.1 has labeled the 40 gold holdout cases. Without them the read covers silver only.
- [ ] **C9.3 is recorded (D-047),** as the contract's meeting notes require before read #1.
- [ ] **Read #1's pre-registration is merged** (PR #11) with all three approving. Its system section names the commit, and its Status line no longer says Draft.
- [x] **Sending the holdout charts to the extraction model** is allowed by NDA section 3 (see below).
- [ ] **The read clone is set up** (below), after the freeze merges.
- [ ] **The OpenRouter key is in the read clone's `.env`,** and nothing else is running on the account that day.

## The read clone

The working trees Claude Code works in never hold the holdout files. Each has a sparse checkout that leaves out the three guarded paths (D-008), so no pull, merge or checkout writes them there. `git sparse-checkout list` shows the rules. The holdout exists only in a separate clone that the steward alone uses, for the gold half's labeling (D-048) and for the read. Set it up once, after the freeze (B9.3) merges, in a short folder (Windows paths stay under about 150 characters):

```powershell
git clone https://github.com/OneTrickBreach/Policy-Lens-Project.git C:\pl-read
cd C:\pl-read
uv sync --locked --extra track-c
New-Item -ItemType Directory -Force .cache | Out-Null
Copy-Item -Recurse "<your main clone>\.cache\hf" .cache\hf   # the pinned models, about 5.5 GB, no download
```

Then put the OpenRouter key into that clone's `.env` yourself, the same way as in the main clone. Never open the read clone in Claude Code. The loader refuses there anyway.

## Running it

From the read clone, in your own terminal (PowerShell):

```powershell
cd C:\pl-read
git checkout main; git pull
git status            # must be clean
$env:POLICYLENS_HOLDOUT_READ = "read-1"
uv run python scripts/holdout_read.py read-1
Remove-Item Env:POLICYLENS_HOLDOUT_READ
```

- **It runs PolicyLens on every holdout case** (about 240): retrieval, three extraction samples each, stages 1 and 2.
- **Expect about 13 hours and about 800 free-model requests,** close to OpenRouter's 1,000-a-day allowance. If the day's allowance runs out the run stops. Run it again the next day: every answer already received is cached, and the log records both attempts.
- **It writes `evals/results/<date>-read-1/`:**
  - `config.json`: the commit, the tree, the models, and the frozen files' hashes;
  - `metrics.json`: per pool, evidence recall, span validity, support precision, refuting-citation precision and retrieval recall, each with its Wilson interval;
  - `citations.jsonl`: each case's citations, with no status or outcome.

  Read #1 computes no outcome, coverage or false-approval number.

## After the read

In the read clone:

```powershell
git checkout -b c/C9.4-read-1-results
git add evals/results                 # the read's new folder; nothing else there is untracked
git add -f evals/holdout_reads.log    # *.log is git-ignored, so -f; the log is the record of every open
git status                            # only the results folder (config, metrics, citations) and the log
git commit -m "C9.4 Holdout read #1"
git push -u origin c/C9.4-read-1-results
```

- Open a PR. The results stay confidential under the NDA (item C2) until read #2 is reported. They aren't shown in class or outside the team.
- Any later change to the system that read #1's results influenced is noted in the report (§11.3, step 4).
- Read #2's pre-registration lists the changes merged after read #1, starting with Track B's three `metrics.py` fixes (#17), which waited so that read #1 ran the pre-registered code.

## Read #2 (C12.1)

Read #2's pre-registration is `evals/preregistration/read-2.md`. The steps are read #1's, with these changes.

### Before read #2

- [ ] **Read #2's pre-registration is merged** with all three approving, and its Status line no longer says Draft.
- [ ] **The read clone is on main's head, synced to the lock.** The lock changed after read #1 (D-059):

  ```powershell
  cd C:\pl-read
  git checkout main; git pull
  uv sync --locked --extra track-c
  ```
- [ ] **The verifier checkpoint is in the read clone** (D-056). The pipeline refuses weights with any other hash:

  ```powershell
  gh release download verifier-v1 -D .cache\verifier\v1\lr3e-05-won-e5-s20261030
  ```
- [ ] **The HF models are in `.cache\hf`.** They're copied there for read #1. Copy them again only if the folder is gone.
- [ ] **The LLM cache stays as it is.** The read clone's `.cache\llm` holds read #1's extraction answers. Read #2 sends the same requests (the model, prompt, documents and retrieved text haven't changed), so it gets those answers back. Its pre-registration says so, and `metrics.json` counts the calls cached and made. Don't move or clear the folder.
- [ ] **The OpenRouter key is in the read clone's `.env`,** in case some calls aren't cached.

### Running read #2

```powershell
cd C:\pl-read
git status            # must be clean
$env:POLICYLENS_HOLDOUT_READ = "read-2"
uv run python scripts/holdout_read.py read-2
Remove-Item Env:POLICYLENS_HOLDOUT_READ
```

- **It checks the row freeze first.** Before the models load and before any holdout file opens, it checks every card row against `evals/row_freeze.json`, and B0's rules against F3/b0's frozen file. On any difference it refuses and names the row, as `uv run python -m policylens.eval.row_freeze check` would. A refusal opens nothing and logs nothing, so the read can run once the difference is resolved by PR.
- **It runs the frozen pipeline once, gated** (D-056, rule 5 at D-055's 0.3161), on every holdout case. It scores that one run in both stage-2 modes:
  - **advisory**, the reported mode (D-047): each would-be approval escalates;
  - **gate**, beside it.

  The two differ only in outcomes. Every citation, verdict and status is the same.
- **Then B0 and B1, as frozen** (card F3's rows), on the same cases and labels. The read reports PolicyLens beside them (specification §4), and the holdout is opened only twice, so they run in this read.
- **It also opens the frozen injection manifests** (D-053's re-frozen file), for silver's near-miss catch rate. The log records that open, as it records every other.
- **How long it takes:**
  - **PolicyLens,** with read #1's answers cached: about 10 minutes of local models. Any call not cached is made fresh: about 800 free calls and 13 hours if nothing is, as for read #1;
  - **B0:** seconds;
  - **B1:** about 240 free calls, all fresh, since read #1 didn't run it. That's 2 to 4 hours, at C11.1's pace (63 s an uncached case) or Dec 1's slower one (about a call a minute).
  - So with PolicyLens cached, read #2 takes about 240 of the day's 1,000 calls. Nothing else should run on the account that day.
  - If the day's allowance runs out, the run stops and writes nothing. Run it again the next day: the answers already received are cached, and the log records both attempts.
- **It writes `evals/results/<date>-read-2/`:**
  - `config.json`: the commit, the tree, the models, the frozen files' hashes, and the two modes with the threshold;
  - `config.json` also records each baseline's models and prompt versions, and B0's rules file with its hash;
  - `metrics.json`, under `systems`:
    - `pipeline`, with its `modes`: advisory and then gate, each pool's full §11.1 suite with Wilson intervals;
    - `b0` and `b1`, each pool's suite;
    - for each system, `extraction` (the LLM calls cached and made; not for B0) and `cost_and_latency`;
  - `decisions.jsonl`: PolicyLens's gated decisions. `policylens.eval.holdout.advisory` gives the advisory ones from them;
  - `decisions-b0.jsonl` and `decisions-b1.jsonl`.

### After read #2

As after read #1. Use the branch `c/C12.1-read-2-results`, and commit message `C12.1 Holdout read #2`. Commit only the results folder (config, metrics, the three decision files) and the log. Holdout cases, labels and results stay confidential under the NDA (item C2) until read #2's results are reported (§11.3, step 5).

## Sending the holdout to the extraction model

- **The read sends every holdout chart to the pinned extraction model on OpenRouter,** as every pipeline run does with dev cases.
- **The NDA allows exactly that** (section 3, "The holdout"): during each scheduled read, the pipeline may send holdout case text to its pinned OpenRouter models, as that text is synthetic. No other confidential material goes to any model or external service, so the read sends no label, manifest or result.
- The pre-registration records this as the rule for read 1 (PR #11, Track B's review).
