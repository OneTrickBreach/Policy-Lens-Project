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
- [ ] **The team agreed to send the holdout charts to the extraction model** (see below).
- [ ] **The OpenRouter key is in `.env`,** and nothing else is running on the account that day.

## Running it

From the repository, in your own terminal (PowerShell):

```powershell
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

```powershell
git checkout -b c/C9.4-read-1-results
git add evals/results/<date>-read-1 evals/holdout_reads.log
git commit -m "C9.4 Holdout read #1"
git push -u origin c/C9.4-read-1-results
```

- Open a PR. The results stay confidential under the NDA (item C2) until read #2 is reported. They aren't shown in class or outside the team.
- Any later change to the system that read #1's results influenced is noted in the report (§11.3, step 4).

## Sending the holdout to the extraction model

- **The read sends every holdout chart to the free extraction endpoint,** as every pipeline run does with dev cases.
- **Why that needs the team's OK.** The NDA (C2) lists the holdout's places as the repository, behind the guard, and the steward's machine. Free OpenRouter endpoints may keep prompts.
- **Before the read, the team agrees one of these:**
  - the system's own model calls are part of the read;
  - the read runs extraction on a paid endpoint that keeps no prompts, which needs the paid-model OK (D-023's guards);
  - something else.

  Record the choice in the pre-registration.
