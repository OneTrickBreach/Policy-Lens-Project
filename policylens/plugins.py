"""Load another row's model by import path: the hook card F2's and F3's classical rows use.

Track B's classical models (logistic regressions on cards F2 and F3) live in Track B's own
modules. Track C's scripts load them by name, `package.module:factory`, so neither track
edits the other's files:
- **F2**, a stage-2 scorer (`verify.nli.NLIScorer`): `scripts/validate_stage2.py --scorer`
  and `scripts/run_eval.py pipeline --scorer` (`verify.nli.load_scorer`);
- **F3**, a per-case system (`baselines.classical.ClassicalModel`):
  `scripts/run_eval.py classical --classical` (`baselines.classical.load`).

Only factories inside `policylens` load, so the code that made a run is the commit its
config.json names. Both hooks require the model's file (`--scorer-arg`, `--classical-arg`:
its weights), call the factory with it, and name the model `<name>@<12 hex of the file's
SHA-256>`, as a C10.3 checkpoint is named (`weights_tag`). So a decision's provenance and a
recorded operating point (`decide/thresholds.py`) are tied to those exact weights. A path
into the holdout is refused before anything opens it.
"""

import hashlib
import importlib
import re
from pathlib import Path

_SPEC = re.compile(r"policylens(?:\.[A-Za-z_]\w*)+:[A-Za-z_]\w*")


def load(spec: str, arg: Path | None = None):
    """What `spec`'s factory returns, called with `arg` if one is given."""
    from policylens.eval.runner import refuse_holdout

    if not _SPEC.fullmatch(spec):
        raise ValueError(f"{spec!r}: name a factory inside policylens, as package.module:factory")
    module_name, attr = spec.split(":")
    factory = getattr(importlib.import_module(module_name), attr, None)
    if not callable(factory):
        raise ValueError(f"{spec}: {module_name} has no callable {attr}")
    return factory() if arg is None else factory(refuse_holdout(Path(arg)))


def weights_tag(path: Path) -> str:
    """The first 12 hex digits of the file's SHA-256, for the model's name."""
    from policylens.eval.runner import refuse_holdout

    return hashlib.sha256(refuse_holdout(Path(path)).read_bytes()).hexdigest()[:12]


def require_file(arg: Path | None, flag: str) -> Path:
    """The model's file, which both hooks need so the model is named by its weights."""
    if arg is None:
        raise ValueError(f"pass the model's file with {flag}, so the run names the model by its "
                         "weights' hash")  # fmt: skip
    return Path(arg)
