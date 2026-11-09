"""WA5: the scrub check finds tokens and licensed text in any ref's history, and never reads
the holdout. A throwaway repository in tmp_path; every planted value is built at run time, so no
real-looking token is ever committed here."""

import subprocess

import pytest

from policylens import config, scrub

FAKE_KEY = "sk-or-" + "v1-" + "0" * 64
FAKE_GH = "gh" + "p_" + "A" * 36
HOLDOUT = config.CASES_HOLDOUT_DIR.relative_to(config.REPO_ROOT).as_posix()


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   cwd=repo, check=True, capture_output=True)  # fmt: skip


def _commit(repo, files: dict[str, str], message: str):
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, {"README.md": "Nothing here.\n"}, "start")
    return tmp_path


def test_a_clean_history_passes(repo):
    found = scrub.scan(repo)
    assert found["fail"] == {} and found["review"] == {}


def test_tokens_are_found_in_any_ref_even_once_deleted(repo):
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, {"notes/key.txt": f"key={FAKE_KEY}\n"}, "add a key")
    _commit(repo, {"notes/key.txt": "key=removed\n"}, "remove it")
    _git(repo, "switch", "-q", "main")
    _commit(repo, {"README.md": "Still nothing.\n"}, f"oops {FAKE_GH}")
    found = scrub.scan(repo)
    assert found["fail"]["OpenRouter key"] == {"notes/key.txt"}  # on another branch, deleted
    assert any(p.startswith("commit message ") for p in found["fail"]["GitHub token"])


def test_a_committed_env_file_fails(repo):
    _commit(repo, {scrub.ENV_FILE: "X=1\n", ".env.example": "X=\n"}, "env")
    assert scrub.scan(repo)["fail"] == {"a committed env file": {scrub.ENV_FILE}}


def test_licensed_text_fails_and_publisher_names_are_listed_to_look_at(repo):
    _commit(repo, {
        "a.md": "CPT only copyright 2025 American Medical Association. All rights reserved.\n",
        "b.md": "Rating: Usually " + "Appropriate. Relative Radiation Level.\n",
        "c.md": "We never send Carelon or eviCore text to a model (D-014).\n",
        "d.md": "Lumbar MRI (72148) and offsets 172148 and 7214.8\n",
    }, "licensed")  # fmt: skip
    found = scrub.scan(repo)
    assert found["fail"]["AMA CPT notice"] == {"a.md"}
    assert found["fail"]["ACR rating table"] == {"b.md"}
    assert "commercial guideline notice" not in found["fail"]  # a name alone isn't a notice
    assert found["review"]["names a commercial guideline's publisher"] == {"c.md"}
    assert found["review"]["a lumbar MRI CPT code"] == {"d.md"}


def test_the_holdout_is_never_read_or_reported(repo):
    _commit(repo, {f"{HOLDOUT}/cases.jsonl": f"{FAKE_KEY}\n"}, "holdout")
    found = scrub.scan(repo)
    assert found["fail"] == {}
    assert all(not p.startswith(HOLDOUT) for rules in found.values() for ps in rules.values()
               for p in ps)  # fmt: skip


def test_the_report_names_paths_and_rules_never_what_matched(repo):
    _commit(repo, {"k.txt": FAKE_KEY}, "k")
    text = scrub.report(scrub.scan(repo), refs=1)
    assert "FAIL: OpenRouter key, in 1 path(s):" in text and "  k.txt" in text
    assert FAKE_KEY not in text and "holdout files are skipped" in text
