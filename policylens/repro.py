"""What makes a run repeatable, set and recorded at its start (E9.3, WC3).

- **Seeds.** Every random draw that can change a result uses its own seeded generator: the
  split (`data/splits.py`, seed 20261030), the difficulty injections and order banks
  (`data/notes/`), and the extraction samples (seeds 1 and 2, `extract/spans.py`). The one
  global draw is the LLM client's retry jitter (`llm/client.py`), which changes only how long
  it waits. `seed_everything` still seeds Python's, NumPy's and, where it is installed,
  PyTorch's global generators before a run, so that a later change that forgets to pass a
  seed stays repeatable, and the run records the seed it used.
- **The environment.** Python, the OS, the machine, the `uv.lock` hash, and the GPU when
  PyTorch is installed. A result is reproduced on the same lock file; the rest says where it
  ran.

PyTorch is imported only if it is installed (the Track C machine): plain `uv sync` leaves it
out, and nothing here installs or downloads anything.
"""

import hashlib
import importlib.util
import os
import platform
import random
import sys

import numpy as np

from policylens.config import REPO_ROOT

SEED = 20261030  # the project's seed: the split's and the note generator's too
LOCK_FILE = REPO_ROOT / "uv.lock"


def _torch():
    """PyTorch, if it is installed and imports; else None. A broken install never stops a run
    that doesn't need it (B0, the replays)."""
    if importlib.util.find_spec("torch") is None:
        return None
    try:
        import torch
    except Exception:  # noqa: BLE001 - any import failure means: no torch here
        return None
    return torch


def seed_everything(seed: int = SEED) -> int:
    random.seed(seed)
    np.random.seed(seed % 2**32)
    if (torch := _torch()) is not None:
        torch.manual_seed(seed)
    return seed


def lock_sha256() -> str | None:
    return hashlib.sha256(LOCK_FILE.read_bytes()).hexdigest() if LOCK_FILE.exists() else None


def environment() -> dict:
    """Where this run ran: enough to say whether another machine should match it."""
    env = {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpus": os.cpu_count(),
        "uv_lock_sha256": lock_sha256(),
        "numpy": np.__version__,
    }
    if (torch := _torch()) is not None:
        env["torch"] = torch.__version__
        try:
            env["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        except Exception:  # noqa: BLE001 - a driver problem is recorded, not raised
            env["gpu"] = "unavailable"
    return env


def python_matches(pinned: str | None = None) -> tuple[bool, str]:
    """Whether this Python is the version `.python-version` pins (major.minor)."""
    pinned = pinned or (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip()
    running = f"{sys.version_info.major}.{sys.version_info.minor}"
    return running == ".".join(pinned.split(".")[:2]), running
