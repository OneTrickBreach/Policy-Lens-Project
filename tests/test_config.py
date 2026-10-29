import os

from policylens import config


def test_hf_cache_lives_in_the_repo():
    assert config.HF_HOME == config.REPO_ROOT / ".cache" / "hf"
    assert os.environ["HF_HOME"] == str(config.HF_HOME)


def test_repo_root_holds_the_project_files():
    assert (config.REPO_ROOT / "pyproject.toml").is_file()
    assert (config.REPO_ROOT / "PLAN.md").is_file()


def test_guarded_paths_match_claude_md():
    # These constants are what generation and the holdout loader must use (D-008).
    def rel(p):
        return p.relative_to(config.REPO_ROOT).as_posix()

    assert rel(config.GOLD_HOLDOUT) == "data/gold/holdout.jsonl"
    assert rel(config.SILVER_HOLDOUT) == "data/gold/silver_holdout.jsonl"
    assert rel(config.CASES_HOLDOUT_DIR) == "data/cases/holdout"
