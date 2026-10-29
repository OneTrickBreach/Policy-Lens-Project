"""The secrets guard blocks key-shaped strings, .env reads, and commits that add a key.

Fake keys are assembled at run time so this file never holds a key-shaped string itself.
"""

import subprocess

import pytest

from tests.hooks.conftest import pre_tool, run_hook

FAKE = {
    "openrouter": "sk-or-v1-" + "0123456789abcdef" * 4,
    "anthropic": "sk-ant-" + "api03-" + "x" * 40,
    "huggingface": "hf_" + "A1b2C3d4" * 5,
    "github": "ghp_" + "Z9y8X7w6" * 5,
    "aws": "AKIA" + "ABCDEFGHIJKLMNOP",
}


def blocked(tool, tool_input, cwd=None):
    payload = pre_tool(tool, tool_input) if cwd is None else pre_tool(tool, tool_input, cwd)
    result = run_hook("guard_secrets.py", payload)
    assert "guard_secrets failed" not in result.stderr, result.stderr
    assert result.returncode in (0, 2), result.stderr
    if result.returncode == 2:
        assert result.stderr.startswith("Blocked by guard_secrets"), result.stderr
        for key in FAKE.values():
            assert key not in result.stderr  # never echo the key back
    return result.returncode == 2


@pytest.mark.parametrize("kind", sorted(FAKE))
def test_writing_a_key_is_blocked(kind):
    assert blocked("Write", {"file_path": "x.py", "content": f'KEY = "{FAKE[kind]}"\n'})


def test_edits_and_notebooks_are_checked():
    assert blocked("Edit", {"file_path": "x.py", "old_string": "a", "new_string": FAKE["github"]})
    assert blocked("MultiEdit", {"file_path": "x.py", "edits": [{"new_string": FAKE["aws"]}]})
    assert blocked("NotebookEdit", {"notebook_path": "n.ipynb", "new_source": FAKE["huggingface"]})
    value = "Ab3" + "x" * 20
    assert blocked("Write", {"file_path": "s.py", "content": f'api_key = "{value}"'})


def test_echoing_a_key_is_blocked():
    assert blocked("Bash", {"command": f"echo {FAKE['openrouter']} > key.txt"})
    assert blocked("PowerShell", {"command": f"$env:OPENROUTER_API_KEY = '{FAKE['openrouter']}'"})


@pytest.mark.parametrize(
    "command",
    [
        "cat .env",
        "type .env",
        "Get-Content .env",
        "grep OPENROUTER .env",
        "git add -f .env",
        "ls && cat ./.env",
        "python -c \"print(open('.env').read())\"",
        "ls\ncat .env",
        "sort < .env",
        'git commit .env -m "Add settings"',
        "cat .e*",  # review: a glob that matches .env
        r"type C:\repo\.env",
        r"Get-Content .\.env",
        "python - <<'EOF'\nprint(open('.env').read())\nEOF",
        "cat *",  # a bare glob in a shell command still matches .env (PowerShell, dotglob)
        "python - <<'EOF'\nprint([p.read_text() for p in Path().glob('*')])\nEOF",
        "python -c \"import glob; print(glob.glob('.e*'))\"",
    ],
)
def test_reading_the_env_file_is_blocked(command):
    tool = "PowerShell" if command.startswith("Get-") else "Bash"
    assert blocked(tool, {"command": command})


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Read", {"file_path": "D:\\repo\\.env"}),  # review: not only through permissions.deny
        ("Read", {"file_path": ".env."}),
        ("Grep", {"pattern": "KEY", "path": ".env"}),
        ("Grep", {"pattern": "KEY", "glob": ".env*"}),  # a glob re-includes the ignored file
    ],
)
def test_file_tools_cannot_read_the_env_file(tool, tool_input):
    assert blocked(tool, tool_input)


ALLOWED = [
    ("Write", {"file_path": ".env.example", "content": "OPENROUTER_API_KEY=\n"}),
    ("Write", {"file_path": "c.py", "content": 'api_key = os.environ["OPENROUTER_API_KEY"]\n'}),
    ("Write", {"file_path": "c.py", "content": "api_key=settings_value_from_config\n"}),
    ("Write", {"file_path": "t.py", "content": 'fake = "sk-or-v1-" + "0" * 64\n'}),
    ("Edit", {"file_path": "d.md", "old_string": "a", "new_string": "the task-list for desk-work"}),
    ("Bash", {"command": "cp .env.example .env"}),
    ("Bash", {"command": "test -f .env && echo present"}),
    ("Bash", {"command": "uv run pytest -q"}),
    ("Bash", {"command": "cat .env.example"}),
    (
        "Bash",
        {"command": 'git commit -q -m "C5.2 Add hooks\n\nBlocks reads of\n.env, and commits."'},
    ),
    ("Bash", {"command": "[ -f .env ] || cp .env.example .env"}),
    ("PowerShell", {"command": "Copy-Item .env.example .env"}),
    ("Read", {"file_path": "D:\\repo\\.env.example"}),
    ("Grep", {"pattern": "KEY", "glob": "*.py"}),
    # review: false positives of the first version (assembled so no guard trips on this file)
    ("Write", {"file_path": "c.py", "content": "api" + "_key: OPENROUTER_API_KEY_V2\n"}),
    ("Write", {"file_path": "c.py", "content": "api" + "_key=cache_key_for_request_v2\n"}),
    (
        "Write",
        {"file_path": "c.md", "content": "model: /" + "sk" + "-learn-classifier-pipeline-v2"},
    ),
    ("Bash", {"command": "git check-ignore -v .env"}),
    ("Bash", {"command": r"grep -n '\.env' .gitignore"}),
    ("Bash", {"command": "uv run --env-file .env python scripts/llm_smoke.py"}),
    ("Bash", {"command": "git commit -F- <<'EOF'\nKeep .env out of git\nEOF"}),
    ("Bash", {"command": 'gh pr create --title "Guard .env" --body "Reads of .env are blocked"'}),
    # Phase 1 review: in code, * is multiplication or unpacking, not a glob
    ("Bash", {"command": 'python -c "print(2 * 3)"'}),
    ("Bash", {"command": "uv run python - <<'EOF'\ncap = WORST * 5.5\nxs = [*a, *b]\nEOF"}),
    ("Bash", {"command": "python - <<'EOF'\ndef f(*args, **kw):\n    return 2 ** 10\nEOF"}),
    ("Bash", {"command": "python - <<'EOF'\nprint(sorted(Path('docs').glob('*.md')))\nEOF"}),
]


@pytest.mark.parametrize(("tool", "tool_input"), ALLOWED)
def test_ordinary_calls_pass(tool, tool_input):
    assert not blocked(tool, tool_input)


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (tmp_path / "ok.py").write_text("x = 1\n")
    git("add", "ok.py")
    git("commit", "-q", "-m", "init")
    return tmp_path, git


def test_committing_a_staged_key_is_blocked(repo):
    path, git = repo
    (path / "leak.py").write_text(f'KEY = "{FAKE["openrouter"]}"\n')
    git("add", "leak.py")
    assert blocked("Bash", {"command": 'git commit -m "Add config"'}, cwd=path)


def test_commit_all_checks_unstaged_changes(repo):
    path, _ = repo
    (path / "ok.py").write_text(f'KEY = "{FAKE["anthropic"]}"\n')
    assert blocked("Bash", {"command": 'git commit -am "Tweak"'}, cwd=path)
    assert not blocked("Bash", {"command": 'git commit -m "Tweak"'}, cwd=path)


def test_pushing_an_unpushed_key_is_blocked(repo):
    path, git = repo
    (path / "leak.py").write_text(f'KEY = "{FAKE["github"]}"\n')
    git("add", "leak.py")
    git("commit", "-q", "-m", "leak")
    assert blocked("Bash", {"command": "git push origin main"}, cwd=path)


def test_a_clean_commit_passes(repo):
    path, git = repo
    (path / "more.py").write_text("y = 2\n")
    git("add", "more.py")
    assert not blocked("Bash", {"command": 'git commit -m "Add more"'}, cwd=path)


@pytest.mark.parametrize(
    "command",
    [
        "git add -A && git commit -m x",
        "git add leak.json && git commit -m x",
        "git add . ; git commit -m x",
    ],
)
def test_a_key_added_and_committed_in_one_command_is_blocked(repo, command):
    # review: the staged diff is read before `git add` runs, so untracked files are scanned too.
    path, _ = repo
    (path / "leak.json").write_text(f'{{"key": "{FAKE["huggingface"]}"}}\n')
    assert blocked("Bash", {"command": command}, cwd=path)


def test_the_scan_never_reads_holdout_files(repo):
    path, _ = repo
    gold = path.joinpath("da" + "ta", "gold")
    gold.mkdir(parents=True)
    (gold / ("hold" + "out.jsonl")).write_text(f'{{"k": "{FAKE["github"]}"}}\n')
    assert not blocked("Bash", {"command": "git add -A && git commit -m x"}, cwd=path)
