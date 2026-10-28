# Claude Code hooks (C5.2)

Four hooks in `.claude/hooks/`, wired in `.claude/settings.json` (PLAN.md §15). They are stdlib-only Python, run with `uv run --no-project` (about 80 ms each), so they work before `uv sync` and on every OS. Tests replay real hook payloads through each script: `uv run pytest tests/hooks`.

| Hook | Event | Blocks or does |
|---|---|---|
| `guard_holdout.py` | PreToolUse: Read, Write, Edit, MultiEdit, NotebookEdit, Grep, Glob, Bash, PowerShell | Any call that names `data/gold/holdout.jsonl`, `data/gold/silver_holdout.jsonl` or `data/cases/holdout/`. It sees through case changes, backslashes, `..`, `cd`, `git -C`, Git Bash and WSL drive prefixes, and globs (including brace globs). It also blocks naming `data/`, `data/gold/` or `data/cases/` themselves (except to `mkdir`), recursive commands over the repo root (`grep -r .`, `tar`, `find -exec`), and ripgrep with ignore files off. |
| `guard_secrets.py` | PreToolUse: Write, Edit, MultiEdit, NotebookEdit, Bash, PowerShell | Key-shaped strings (OpenRouter, Anthropic, `sk-`, AWS, Hugging Face, GitHub, `api_key=` values) in new text or commands; any command that names `.env`, except creating it from `.env.example` or testing that it exists; a `git commit` whose staged changes, or a `git push` whose unpushed commits, add a key. It names the file, never the key. |
| `ruff_post.py` | PostToolUse: Write, Edit | `ruff format` and `ruff check --fix` on the edited `.py` file. Unused imports and variables are left for `ruff check .`, so an import added before its use survives. Unfixable errors are shown to Claude (exit 2). |
| `stop_tests.py` | Stop | `pytest -q -m "not slow"` when a `.py` file differs from HEAD. A failure keeps Claude working (exit 2); `stop_hook_active` prevents a loop. |

Both guards parse commands with `_shell.py`: quoted strings stay whole even across lines, and unquoted newlines, `;`, `&&`, `|` and redirects split commands. The message of a `git commit` or `git tag` is text, not a path, so it may mention guarded paths or `.env`; it is still scanned for keys.

**Failing closed.** Both guards block when they crash (exit 2), and carry `"onFailure": "block"` so a missing interpreter blocks too. That key needs Claude Code v2.1.295 or later; on older versions a guard that cannot start lets the call through.

**Editing a guard.** A broken live guard blocks every tool call, including the edit that would fix it. Copy `.claude/hooks/` to a scratch folder, edit there, run `POLICYLENS_HOOKS_DIR=<folder> uv run pytest tests/hooks`, then copy the files back in one command.

## Other walls

The holdout guard is a seatbelt against accidents, not a sandbox. Behind it:
- `permissions.deny` blocks Read and Edit on the guarded paths and on `.env`. Claude Code applies Read rules to Grep, Glob and Bash file commands on a best-effort basis.
- `.ignore` makes ripgrep and the Grep tool skip the guarded paths.
- `.gitattributes` marks them `-diff`, so `git diff`, `show`, `log -p` and `grep` print "Binary files differ" instead of case text.
- `eval/holdout.py` (Week 9) is the only code that loads the holdout, and only with `POLICYLENS_HOLDOUT_READ` set (PLAN.md §11.3).

**Known gaps:** a script that builds the path at run time; `grep -r` with no path argument; a PowerShell pipeline with no path; deliberate obfuscation such as `$(...)`. Code that writes the holdout (B6.4, B7.1) takes its paths from `policylens/config.py`, is tested on `tmp_path`, and is run by a person outside Claude Code.

## Checked by hand on Oct 28

- The Grep tool honors `.ignore`, but a Grep `glob` overrides it and re-includes ignored files, so the guard checks Grep globs against the holdout names.
- The Glob tool ignores `.ignore`, so the guard checks Glob patterns itself.
- Edits to `.claude/settings.json` take effect mid-session. In a live session, a Read, a Bash `cat`, a Bash glob, a Grep and a PowerShell `Get-Content` of guarded paths were all blocked, and so was `cat .env`.
