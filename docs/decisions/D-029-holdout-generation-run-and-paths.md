# D-029: Holdout generation is run by a person, and everything it writes stays in the guarded holdout directory

- **Status:** Proposed (Track B; awaiting Track C's review)
- **Date:** 2026-10-30
- **Decided by:** Track B (data steward)

## Context
- **B7.1 has to write the holdout.** Its 240 cases come from the same generator as the dev partitions. CLAUDE.md and D-008 forbid any agent from writing holdout files.
- **The generation record says what was planted.** It holds each case's planned status per concept and every planted span. For the holdout that is label-grade truth, so a record outside the guarded paths would leak the holdout as surely as the labels would.
- **`policylens/config.py` names only three guarded paths**: the two holdout label files and `data/cases/holdout/`. Adding one is a Track C change.

## Decision
- **A person runs it.** `generate --partition holdout` refuses to start when `CLAUDECODE` is set, which Claude Code sets in every command it runs. The person runs it in their own terminal.
- **Everything stays in one guarded place.** Holdout cases go to `data/cases/holdout/holdout.jsonl`, and their generation records go beside them to `data/cases/holdout/generation.jsonl`. Both paths are built from `config.CASES_HOLDOUT_DIR`. Nothing holdout is written under `data/manifests/`. The holdout's `InjectionManifest`s and `silver_holdout.jsonl` are written by the same kind of person-run command, once the tree exists.
- **Committed by the person** (D-019), in a commit of its own, never mixed with code. Reviews of the branch exclude the path (`git diff ... -- . ':!data/cases/holdout'`).

## Alternatives considered
- **A new guarded `data/manifests/holdout/` directory:** it mirrors the dev layout, but it needs a config and hook change from Track C, and until then it would be unguarded.
- **Leaving the holdout records uncommitted:** this hides them, but then nothing would show that the holdout was generated before anyone read it, and its silver labels couldn't be rebuilt on another machine.

## Consequences
- **`eval/holdout.py` (C9.4) reads holdout cases from `data/cases/holdout/holdout.jsonl`.** Track C should confirm the file name, or say which one it expects.
- **The `CLAUDECODE` check is a seatbelt, not a wall.** A person can still unset the variable. The hook and D-008 remain the rules.
- **Resuming is the same as for dev:** a rerun keeps every slot already in the generation record, so an interrupted holdout run continues without regenerating anything.
