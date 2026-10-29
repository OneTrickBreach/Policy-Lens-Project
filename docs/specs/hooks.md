# Claude Code hooks (C5.2)

Four hooks in `.claude/hooks/`, wired in `.claude/settings.json` (PLAN.md §15). They are stdlib-only Python, run with `uv run --no-project` (about 80 ms each), so they work before `uv sync` and on every OS. Tests replay real hook payloads through each script and run the exact `settings.json` commands: `uv run pytest tests/hooks`.

| Hook | Event | Blocks or does |
|---|---|---|
| `guard_holdout.py` | PreToolUse: Read, Write, Edit, MultiEdit, NotebookEdit, Grep, Glob, Bash, PowerShell | Any call that can reach `data/gold/holdout.jsonl`, `data/gold/silver_holdout.jsonl` or `data/cases/holdout/`. See the rules below. |
| `guard_secrets.py` | PreToolUse: Read, Grep, Write, Edit, MultiEdit, NotebookEdit, Bash, PowerShell | See the rules below. |
| `ruff_post.py` | PostToolUse: Write, Edit | `ruff format` and `ruff check --fix` on an edited `.py` file inside the project. Unused imports and variables are left for `ruff check .`, so an import added before its use survives. Unfixable errors are shown to Claude (exit 2). |
| `stop_tests.py` | Stop | `pytest -q -m "not slow"` when a `.py` file differs from HEAD. A failure keeps Claude working (exit 2); `stop_hook_active` prevents a loop. |

## What the holdout guard blocks

- **Naming a guarded path.** It sees through case, backslashes, `..`, trailing dots (Windows drops them), `cd`, `git -C`, Git Bash and WSL drive prefixes, and any checkout (a second clone or a worktree counts the same as this one).
- **The `config.py` constants** `GOLD_HOLDOUT`, `SILVER_HOLDOUT` and `CASES_HOLDOUT_DIR`, used in a command.
- **Globs that can reach a guarded path.** Brace globs are expanded first, then each path component is matched. A pattern that can match a guarded file, the holdout directory, or any JSON or JSON Lines file inside it is blocked: `data/cases/*/cases.jsonl` and `**/*.jsonl` are blocked; `**/*.py` and `data/cases/dev/*.jsonl` pass.
- **File-name patterns over a search that covers the holdout:** `find -name`, `rg -g`, `grep --include`, PowerShell `-Filter`, and the Grep tool's `glob` (a ripgrep glob overrides `.ignore`).
- **Recursive reads and copies** of the repo root, `data/`, `data/gold/`, `data/cases/` or another checkout's data:
  - `grep -r` (with or without a path);
  - `cp -r`, `rm -r`, `tar`, `zip`, `rsync`;
  - `find` with `-exec` or piped into `xargs`;
  - `Get-ChildItem -Recurse` piped into a reader;
  - ripgrep with ignore files off.
- **Heredoc scripts** (`python - <<EOF`) are checked as code.

Naming `data/` itself is fine when nothing walks it: `ls data`, `git status data`, `git add data/` and `mkdir -p data/gold` all pass. Message text names no files, so it may mention guarded paths: `git commit -m` or `-F- <<EOF`, and `gh pr|issue --title|--body`.

**The shell's directory is not trusted.** A hook's `cwd` did not always match the shell's actual directory in testing. So a glob with no slash (`cat *`) is also checked against the holdout file names, unless the command itself first `cd`s somewhere safe: `cd data/cases/dev && wc -l *.jsonl` passes.

## What the secrets guard blocks

- Key-shaped strings in new text or commands: OpenRouter, Anthropic, long `sk-` keys with digits, AWS, Hugging Face, GitHub, and quoted `api_key` values.
- Reading `.env` with Read, with Grep (by path, or by a glob such as `.env*`), or in a command, including a glob that matches it.
  - Allowed: creating it from `.env.example`, testing that it exists, `git check-ignore`, `--env-file .env`, and a regex such as `'\.env'`.
- A `git commit` whose changes add a key. That covers the staged diff, plus the working tree and untracked files when the same command runs `git add` or `commit -a`. Untracked holdout files are never read, even for this scan.
- A `git push` whose unpushed commits add one.

It names the file, never the key.

## Failing closed

Both guards block when they crash (exit 2), including when their helper module can't load. They also carry `"onFailure": "block"`, so a missing `uv` or interpreter blocks too. That key needs Claude Code v2.1.295 or later. On older versions, a guard that cannot start lets the call through.

**Editing a guard.** A broken live guard blocks every tool call, including the edit that would fix it. Copy `.claude/hooks/` to a scratch folder, edit there, run `POLICYLENS_HOOKS_DIR=<folder> uv run pytest tests/hooks`, then copy the files back in one command.

## Other walls

The holdout guard is a seatbelt against accidents, not a sandbox. Behind it:
- **`permissions.deny`** blocks Read and Edit on the guarded paths and on `.env`. A live Read of a guarded path was refused by the deny rule itself ("denied by your permission settings"), so the `/`-anchored rules work.
- **`.ignore`** makes ripgrep and the Grep tool skip the guarded paths.
- **`.gitattributes`** marks them `-diff`, so `git diff`, `show`, `log -p` and `grep` print "Binary files differ" instead of case text.
- **`eval/holdout.py`** (Week 9) is the only code that loads the holdout, and only with `POLICYLENS_HOLDOUT_READ` set (PLAN.md §11.3).

**Known gaps:**
- a script that builds the path at run time from pieces;
- deliberate obfuscation such as `$(...)` or variables;
- a listing piped into a reader the guard doesn't know.

Code that writes the holdout (B6.4, B7.1) takes its paths from `policylens/config.py`, is tested on `tmp_path`, and is run by a person outside Claude Code.

## Checked by hand on Oct 28

- The Grep tool honors `.ignore`, but a Grep `glob` overrides it and re-includes ignored files. The Glob tool ignores `.ignore`.
- Edits to `.claude/settings.json` take effect mid-session. In a live session, the following were all blocked:
  - a Read, a Bash `cat`, a Bash glob, a Grep and a PowerShell `Get-Content` of guarded paths;
  - `cat .env`;
  - a Grep with `glob: ".env*"`.
- An independent review of the first version found a dozen bypasses and false positives. Each one is now a test, marked "review", in `tests/hooks/`.
