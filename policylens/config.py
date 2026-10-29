"""Paths and environment for PolicyLens.

Importing this module pins the Hugging Face cache inside the repo (HF_HOME=.cache/hf,
PLAN.md §10.3) and loads .env. Import it before any Hugging Face library. Nothing here
opens a data file.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent

CACHE_DIR = REPO_ROOT / ".cache"
HF_HOME = CACHE_DIR / "hf"
LLM_CACHE_DIR = CACHE_DIR / "llm"
EMBEDDING_CACHE_DIR = CACHE_DIR / "embeddings"

DATA_DIR = REPO_ROOT / "data"
POLICIES_DIR = DATA_DIR / "policies"
CRITERIA_DIR = DATA_DIR / "criteria"
CASES_DEV_DIR = DATA_DIR / "cases" / "dev"
MANIFESTS_DIR = DATA_DIR / "manifests"
GOLD_DIR = DATA_DIR / "gold"
GOLD_DEV = GOLD_DIR / "dev.jsonl"
SILVER_DEV = GOLD_DIR / "silver_dev.jsonl"

# Guarded (D-008). Written only by generation runs a person starts by hand, and read only
# by eval/holdout.py at a scheduled read. Take these paths from here; never retype them.
CASES_HOLDOUT_DIR = DATA_DIR / "cases" / "holdout"
GOLD_HOLDOUT = GOLD_DIR / "holdout.jsonl"
SILVER_HOLDOUT = GOLD_DIR / "silver_holdout.jsonl"

EVALS_DIR = REPO_ROOT / "evals"
RESULTS_DIR = EVALS_DIR / "results"

os.environ["HF_HOME"] = str(HF_HOME)
load_dotenv(REPO_ROOT / ".env", override=False)
