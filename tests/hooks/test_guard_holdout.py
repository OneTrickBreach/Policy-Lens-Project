"""The holdout guard blocks every way we know of to reach the holdout, and nothing else.

Several cases came from an independent review of the first version (Oct 28); they are marked.
"""

import subprocess
import sys
import time

import pytest

from tests.hooks.conftest import HOOKS, ROOT, pre_tool, run_hook

WIN_ROOT = str(ROOT)  # backslashes on Windows, as Claude Code sends them
POSIX_ROOT = ROOT.as_posix()
GITBASH_ROOT = "/" + POSIX_ROOT.replace(":", "", 1) if ":" in WIN_ROOT else POSIX_ROOT
OTHER_CLONE = "D:/elsewhere/clone"  # a second checkout or worktree; need not exist


def blocked(tool, tool_input, cwd=ROOT):
    result = run_hook("guard_holdout.py", pre_tool(tool, tool_input, cwd))
    # A crash also exits 2 (fail closed), so a block only counts with the guard's own reason.
    assert "guard_holdout failed" not in result.stderr, result.stderr
    assert result.returncode in (0, 2), result.stderr
    if result.returncode == 2:
        assert result.stderr.startswith("Blocked by guard_holdout (D-008)"), result.stderr
    return result.returncode == 2


BLOCKED_FILE_CALLS = [
    ("Read", {"file_path": f"{WIN_ROOT}\\data\\gold\\holdout.jsonl"}),
    ("Read", {"file_path": f"{WIN_ROOT}\\DATA\\GOLD\\HOLDOUT.JSONL"}),
    ("Read", {"file_path": "data/gold/silver_holdout.jsonl"}),
    ("Read", {"file_path": "./data/gold/../gold/holdout.jsonl"}),
    ("Read", {"file_path": "data/gold/holdout.jsonl."}),  # review: Windows drops the dot
    ("Read", {"file_path": f"{WIN_ROOT}\\data\\cases\\holdout\\case_0001.jsonl"}),
    ("Write", {"file_path": "data/cases/holdout/case_0001.jsonl", "content": "{}"}),
    ("Edit", {"file_path": "Data/Cases/Holdout/x.jsonl", "old_string": "a", "new_string": "b"}),
    ("MultiEdit", {"file_path": "data/gold/holdout.jsonl", "edits": []}),
    ("NotebookEdit", {"notebook_path": "data/cases/holdout/peek.ipynb", "new_source": ""}),
    ("Glob", {"pattern": "data/gold/*.jsonl"}),
    ("Glob", {"pattern": "**/*.jsonl"}),
    ("Glob", {"pattern": "*/*", "path": f"{WIN_ROOT}\\data\\cases"}),
    ("Glob", {"pattern": "*", "path": "data/cases/holdout"}),
    ("Glob", {"pattern": "data/gold/{dev,holdout}.jsonl"}),
    ("Glob", {"pattern": "data/cases/*/gold.jsonl"}),  # review
    ("Glob", {"pattern": "data/cases/hold*"}),
    ("Grep", {"pattern": "physical therapy", "path": "data/gold/holdout.jsonl"}),
    ("Grep", {"pattern": "physical therapy", "path": "data/gold"}),
    ("Grep", {"pattern": "physical therapy", "path": "data/cases"}),
    ("Grep", {"pattern": "physical therapy", "glob": "*holdout*"}),
    ("Grep", {"pattern": "physical therapy", "glob": "*.jsonl"}),
    ("Grep", {"pattern": "PT", "glob": "case-*.jsonl"}),  # review
    ("Grep", {"pattern": "PT", "glob": "*.json"}),  # review
    ("Grep", {"pattern": "PT", "glob": "gold*"}),  # review
    ("Grep", {"pattern": "PT", "glob": "data/cases/*/cases.jsonl"}),
]


@pytest.mark.parametrize(("tool", "tool_input"), BLOCKED_FILE_CALLS)
def test_file_tools_are_blocked(tool, tool_input):
    assert blocked(tool, tool_input)


def test_relative_name_from_inside_data_gold_is_blocked():
    assert blocked("Read", {"file_path": "holdout.jsonl"}, cwd=ROOT / "data" / "gold")


BLOCKED_COMMANDS = [
    "cat data/gold/holdout.jsonl",
    r"type data\gold\HOLDOUT.jsonl",
    "head -5 ./data/gold/silver_holdout.jsonl",
    f'head "{GITBASH_ROOT}/data/gold/silver_holdout.jsonl"',
    "cp data/cases/holdout/case_0001.jsonl /tmp/x.jsonl",
    "ls data/cases/holdout",
    "python -c \"print(open('data/gold/holdout.jsonl').read())\"",
    "uv run python -c \"import glob; print(glob.glob('data/gold/*'))\"",
    "python -c \"import pathlib; print(list(pathlib.Path('data/cases').rglob('*')))\"",
    "cd data/gold && cat *",
    "cd data/cases; cat holdout/case_0001.jsonl",
    "cat data/gold/*.jsonl",
    "wc -l data/*/hold*",
    "git show HEAD:data/gold/holdout.jsonl",
    "git show HEAD:data/cases/holdout/case_0001.jsonl",
    "cp -r data /tmp/backup",
    "grep -rn 'PT' .",
    "grep -R PT data",
    "tar czf all.tgz .",
    "find . -name '*.jsonl' -exec cat {} +",
    "rg --no-ignore 'physical therapy'",
    "rg -uu PT",
    "rg -g '*.jsonl' PT",
    "echo ok\ncat data/gold/holdout.jsonl",
    "echo 'two\nlines' && cat data/gold/holdout.jsonl",
    'git commit data/gold/holdout.jsonl -m "Update labels"',
    "cat < data/gold/silver_holdout.jsonl",
    "python -c \"import glob\nfor f in glob.glob('data/gold/*'): print(open(f).read())\"",
    f'cat "{POSIX_ROOT}/data/gold/"*',
    "cat data/gold/[hH]oldout.jsonl",
    "cat data/gold/[!d]*.jsonl",
    "cat data/gold/holdout.jsonl.",  # review: trailing dot
    # review: globs that name a file inside data/cases/holdout/
    "cat data/cases/*/cases.jsonl",
    "wc -l data/cases/{dev,holdout}/cases.jsonl",
    "head -n 1 data/cases/hold?ut/gold.jsonl",
    "head data/cases/[h]oldout/gold.jsonl",
    "cat data/cases/{dev,{hold,x}out}/cases.jsonl",
    "rg -g 'case-*.jsonl' PT",
    "rg --glob=gold* PT",
    # review: the config.py constants
    'uv run python -c "from policylens import config; print(config.SILVER_HOLDOUT.read_text())"',
    'python -c "from policylens.config import CASES_HOLDOUT_DIR as d; print(list(d.iterdir()))"',
    # review: recursive reads with no path, or through a pipe
    "find . -type f | xargs grep -l saddle",
    "grep -rn 'saddle'",
    # a script in a heredoc is code, and is checked
    "python - <<'EOF'\nprint(open('data/gold/holdout.jsonl').read())\nEOF",
    "uv run python <<EOF\nimport glob\nprint(glob.glob('data/cases/*/*.jsonl'))\nEOF",
]


@pytest.mark.parametrize("command", BLOCKED_COMMANDS)
def test_bash_commands_are_blocked(command):
    assert blocked("Bash", {"command": command})


@pytest.mark.parametrize("command", ["cat data/gold/*", "cat data/gold/hold*"])
def test_globs_in_another_checkout_are_blocked(command):
    # review: globs matched only under this checkout's root; now any checkout's data/ counts.
    assert blocked("Bash", {"command": command}, cwd=OTHER_CLONE)


def test_a_walk_of_another_checkout_that_holds_data_is_blocked(tmp_path):
    (tmp_path / "data" / "cases").mkdir(parents=True)
    assert blocked("Bash", {"command": f'grep -rn PT "{tmp_path.as_posix()}"'})
    assert blocked("Bash", {"command": "grep -rn PT ."}, cwd=tmp_path)
    (tmp_path / "docs").mkdir()
    assert not blocked("Bash", {"command": "grep -rn PT ."}, cwd=tmp_path / "docs")


BLOCKED_POWERSHELL = [
    r"Get-Content .\data\gold\holdout.jsonl",
    r"Get-Content -Path D:\elsewhere\clone\data\cases\holdout\case_0001.jsonl",
    r"Copy-Item -Recurse data\cases C:\tmp",
    r"Get-ChildItem -Recurse data | Get-Content",
    r"Select-String -Path data\gold\* -Pattern PT",
    r"Get-ChildItem -Recurse | Select-String saddle",  # review
    r"gci -r -file | sls saddle",  # review
]


@pytest.mark.parametrize("command", BLOCKED_POWERSHELL)
def test_powershell_commands_are_blocked(command):
    assert blocked("PowerShell", {"command": command})


ALLOWED = [
    ("Read", {"file_path": f"{WIN_ROOT}\\data\\gold\\dev.jsonl"}),
    ("Read", {"file_path": f"{WIN_ROOT}\\policylens\\config.py"}),
    ("Read", {"file_path": f"{WIN_ROOT}\\.claude\\hooks\\guard_holdout.py"}),
    ("Write", {"file_path": "data/cases/dev/case_0001.jsonl", "content": "{}"}),
    ("Edit", {"file_path": "evals/holdout_reads.log", "old_string": "a", "new_string": "b"}),
    ("Glob", {"pattern": "**/*.py"}),
    ("Glob", {"pattern": "*"}),
    ("Glob", {"pattern": "data/cases/dev/*.jsonl"}),
    ("Glob", {"pattern": "*.jsonl", "path": "data/cases/dev"}),  # review
    ("Grep", {"pattern": "holdout"}),
    ("Grep", {"pattern": "holdout", "path": "policylens", "glob": "*.py"}),
    ("Grep", {"pattern": "PT", "path": "data/cases/dev"}),
    ("Grep", {"pattern": "PT", "path": "data/cases/dev", "glob": "*.jsonl"}),  # review
    ("Grep", {"pattern": "PT", "path": "data/gold/dev.jsonl", "glob": "*.jsonl"}),  # review
    ("Bash", {"command": "uv run pytest tests/hooks/test_guard_holdout.py -q"}),
    ("Bash", {"command": 'git commit -m "C5.2 Add the holdout guard"'}),
    ("Bash", {"command": 'git commit -m "B6.4 Write dev cases to data"'}),
    ("Bash", {"command": 'git commit -m "Guard data/gold/holdout.jsonl and data/cases/holdout/"'}),
    (
        "Bash",
        {"command": 'git commit -q -m "C5.2 Add hooks\n\nThe guard blocks data/gold/*\nand data."'},
    ),
    ("Bash", {"command": "git commit -am 'Tidy the holdout.jsonl guard'"}),
    ("Bash", {"command": "git commit -F- <<'EOF'\nFreeze data/gold/holdout.jsonl\nEOF"}),  # review
    ("Bash", {"command": "cat > notes.md <<'EOF'\nholdout.jsonl is frozen\nEOF"}),
    (
        "Bash",
        {"command": 'gh pr create --title "Freeze silver_holdout.jsonl" --body "x"'},
    ),  # review
    ("Bash", {"command": 'gh pr create --body "Writes data/cases/holdout/ from config"'}),  # review
    ("Bash", {"command": 'gh issue comment 12 --body "holdout.jsonl frozen"'}),  # review
    ("Bash", {"command": "git status --short && git diff --stat"}),
    ("Bash", {"command": "mkdir -p data/gold data/cases/dev"}),
    ("Bash", {"command": "cat data/gold/dev.jsonl | head -3"}),
    ("Bash", {"command": "grep -rn TODO policylens tests"}),
    ("Bash", {"command": "find policylens -name '*.py'"}),
    ("Bash", {"command": "find policylens -name '*.py' | xargs wc -l"}),
    ("Bash", {"command": "rg holdout"}),
    ("Bash", {"command": "rg -g '*.py' holdout"}),
    ("Bash", {"command": "rm -rf .pytest_cache"}),
    ("Bash", {"command": "ls -la"}),
    ("Bash", {"command": "cd data/cases/dev && wc -l *.jsonl"}),  # review
    # review: naming data/ is fine when nothing walks it
    ("Bash", {"command": "ls data"}),
    ("Bash", {"command": "ls data/cases"}),
    ("Bash", {"command": "git status data"}),
    ("Bash", {"command": "git add data/"}),
    ("Bash", {"command": "git add data/gold"}),
    ("Bash", {"command": "git -C data/gold log -p ."}),  # holdout diffs show as binary
    ("Bash", {"command": "grep -n data policylens/config.py"}),
    ("Bash", {"command": "rg -n data policylens"}),
    ("Bash", {"command": "echo data"}),
    ("Bash", {"command": "uv run python scripts/make_cases.py --out data"}),
    ("Bash", {"command": 'uv run python -c "print(2 * 3)"'}),
    ("Bash", {"command": "python - <<'EOF'\nx = 2 * 3\nprint(x)\nEOF"}),
    ("PowerShell", {"command": r"Get-Content .\data\gold\dev.jsonl -TotalCount 3"}),
    ("PowerShell", {"command": "git log --oneline -5"}),
    ("PowerShell", {"command": "Get-ChildItem data -Name"}),  # review
    ("PowerShell", {"command": "Get-ChildItem -Recurse -Filter *.py | Measure-Object"}),
    # A python -c script whose dict literal `{..., ...}` once read as a brace glob (Oct 28).
    (
        "Bash",
        {
            "command": 'uv run python -I -c "\nimport json, sys\n'
            "data = {m['id']: m for m in json.load(open(sys.argv[1], encoding='utf-8'))['data']}\n"
            "for mid in ['google/gemma-4-31b-it:free']:\n"
            "    p = data[mid]['pricing']\n"
            "    print(mid, '| in $/M', round(float(p['prompt'])*1e6, 3))\n"
            '" "C:/x/or_models.json"'
        },
    ),
    # ...and one whose empty list `[]` once read as a glob that matches anything.
    ("Bash", {"command": "uv run python -c \"m = {}; print(m.get('params', []), m)\""}),
]


@pytest.mark.parametrize(("tool", "tool_input"), ALLOWED)
def test_ordinary_calls_pass(tool, tool_input):
    assert not blocked(tool, tool_input)


def test_many_cds_stay_fast():
    # review: the set of possible cwds doubled with every cd; 17 cds took over 30 seconds.
    script = "\n".join(f"cd dir{i}" for i in range(60)) + "\nls"
    start = time.perf_counter()
    assert not blocked("Bash", {"command": script})
    assert time.perf_counter() - start < 10


@pytest.mark.parametrize("tool_input", [{"command": None}, {"pattern": None}, {}])
def test_null_fields_do_not_crash_the_guard(tool_input):
    for tool in ("Bash", "Glob", "Grep", "Read"):
        assert not blocked(tool, tool_input)


def test_unreadable_payload_fails_closed():
    result = subprocess.run(
        [sys.executable, str(HOOKS / "guard_holdout.py")],
        input="not json",
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "blocking to be safe" in result.stderr
