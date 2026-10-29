"""Run a system over dev cases and score it (C7.2): decisions, metrics, provenance.

Dev only. Any path with "holdout" in it, and any case whose split isn't "dev", is refused
before it's opened or scored: the holdouts are read twice, by a person, through
eval/holdout.py (D-008, PLAN.md §11.3). Gold and silver are scored separately, each against
its own labels. Every proportion carries its Wilson interval.

A run writes `evals/results/<date>-<name>/`, and never over an existing run:
- config.json: the system, every input file with its SHA-256, the git commit and whether the
  tree had uncommitted changes, models and prompt versions;
- decisions.jsonl: one Decision per case;
- trace.jsonl: per case, what the extraction call did (B1);
- metrics.json: per label pool.
"""

import hashlib
import json
import subprocess
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from policylens.baselines import b0_keywords, b1_naive, git_sha
from policylens.config import REPO_ROOT, RESULTS_DIR
from policylens.eval import metrics
from policylens.eval.derive import derive_outcomes
from policylens.eval.wilson import Proportion
from policylens.schemas import CriteriaTree, Decision, GoldLabel, PARequest

SYSTEMS = ("b0", "b1")


@dataclass(frozen=True)
class Inputs:
    tree: Path
    cases: Sequence[Path]
    labels: Mapping[str, Path] = field(default_factory=dict)  # pool -> GoldLabel JSONL
    b0_rules: Path | None = None


def refuse_holdout(path: Path) -> Path:
    """The path, if it is safe for a dev run; otherwise an error, before anything opens it."""
    # The guarded data is a folder named "holdout" (data/cases/holdout/) and files whose name
    # says holdout (data/gold/holdout.jsonl, silver_holdout.jsonl). Matching those, rather than
    # "holdout" anywhere in the path, leaves unrelated folders that happen to contain it alone.
    resolved = Path(path).resolve()
    if "holdout" in resolved.name.lower() or any(
        part.lower() == "holdout" for part in resolved.parent.parts
    ):
        raise PermissionError(
            f"{path}: the runner never reads holdout data (D-008). Holdout reads go through "
            "eval/holdout.py, run by the evaluation steward."
        )
    return resolved


def _read_jsonl(path: Path, model):
    lines = refuse_holdout(path).read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]


def load(inputs: Inputs) -> tuple[CriteriaTree, list[PARequest], dict[str, list[GoldLabel]]]:
    tree = CriteriaTree.model_validate_json(refuse_holdout(inputs.tree).read_text(encoding="utf-8"))
    cases = [c for path in inputs.cases for c in _read_jsonl(path, PARequest)]
    if not cases:
        raise ValueError("no cases to run")
    if wrong := sorted(c.case_id for c in cases if c.split != "dev"):
        raise PermissionError(f"cases outside the dev split, e.g. {wrong[:3]}: refused (D-008)")
    ids = [c.case_id for c in cases]
    if dupes := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"case IDs appear twice: {dupes[:3]}")
    labels = {pool: _read_jsonl(path, GoldLabel) for pool, path in inputs.labels.items()}
    return tree, cases, labels


def decide_all(
    system: str, cases: Sequence[PARequest], tree: CriteriaTree, inputs: Inputs, *, client, commit
) -> tuple[list[Decision], list[dict]]:
    if system == "b0":
        if inputs.b0_rules is None:
            raise ValueError("B0 needs a rules file")
        ruleset = b0_keywords.load_rules(refuse_holdout(inputs.b0_rules))
        decisions = b0_keywords.run(cases, tree, ruleset, commit=commit)
        return decisions, [{"case_id": d.case_id} for d in decisions]
    if system == "b1":
        results = b1_naive.run(cases, tree, client=client, commit=commit)
        trace = [
            {
                "case_id": r.decision.case_id,
                "failed": r.extraction.failed,
                "problems": r.extraction.problems,
                "candidates": len(r.extraction.candidates),
                "rejected_by_stage_1": r.rejected,
                "model": r.extraction.model,
                "cached": r.extraction.cached,
            }
            for r in results
        ]
        return [r.decision for r in results], trace
    raise ValueError(f"unknown system {system!r}; the systems are {SYSTEMS}")


def _proportion(p: Proportion) -> dict:
    return asdict(p)


def score(
    decisions: Sequence[Decision],
    cases: Sequence[PARequest],
    tree: CriteriaTree,
    labels: Sequence[GoldLabel],
) -> dict:
    """Every implemented metric for one label pool, on the cases that pool labels."""
    outcomes = derive_outcomes(tree, labels)
    mine = [d for d in decisions if d.case_id in outcomes]
    pool_cases = [c for c in cases if c.case_id in outcomes]
    return {
        "cases": len(outcomes),
        "gold_outcomes": dict(sorted(Counter(outcomes.values()).items())),
        "system_outcomes": dict(sorted(Counter(d.outcome for d in mine).items())),
        "coverage": _proportion(metrics.coverage(mine, outcomes)),
        "false_approval_rate": _proportion(metrics.false_approval_rate(mine, outcomes)),
        "decision_accuracy": {
            k: _proportion(v) for k, v in metrics.decision_accuracy(mine, outcomes).items()
        },
        "evidence_recall": {
            k: _proportion(v) for k, v in metrics.evidence_recall(mine, labels, pool_cases).items()
        },
        "span_validity": _proportion(metrics.span_validity(mine, pool_cases)),
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _dirty() -> bool:
    out = subprocess.run(["git", "status", "--porcelain"], cwd=REPO_ROOT, capture_output=True,
                         text=True, check=True)  # fmt: skip
    return bool(out.stdout.strip())


def _write_jsonl(path: Path, rows) -> None:
    """Each row on its own line, LF only, whatever the platform."""
    path.write_text("".join(r + "\n" for r in rows), encoding="utf-8", newline="\n")


def run(
    system: str,
    inputs: Inputs,
    *,
    name: str,
    out_root: Path = RESULTS_DIR,
    client=None,
    commit: str | None = None,
    now: datetime | None = None,
) -> Path:
    """Decide every case, score every label pool, and write the run. Returns its folder."""
    now = now or datetime.now(UTC)
    out = Path(out_root) / f"{now.date().isoformat()}-{name}"
    if out.exists():
        raise FileExistsError(f"{out} exists; a run is never overwritten. Pick another name.")
    tree, cases, labels = load(inputs)
    commit = commit or git_sha()
    decisions, trace = decide_all(system, cases, tree, inputs, client=client, commit=commit)
    files = [inputs.tree, *inputs.cases, *inputs.labels.values()]
    files += [inputs.b0_rules] if system == "b0" and inputs.b0_rules else []
    config = {
        "system": system,
        "name": name,
        "created_at": now.isoformat(),
        "git_sha": commit,
        "git_dirty": _dirty(),
        "tree_version": tree.tree_version,
        "inputs": {str(Path(p)): _sha256(p) for p in files},
        "models": decisions[0].provenance.models,
        "prompt_versions": decisions[0].provenance.prompt_versions,
        "cases": len(cases),
    }
    result = {
        "system": system,
        "extraction_failures": sum(1 for t in trace if t.get("failed")),
        "pools": {pool: score(decisions, cases, tree, rows) for pool, rows in labels.items()},
    }
    out.mkdir(parents=True)
    _write_jsonl(out / "config.json", [json.dumps(config, indent=2)])
    _write_jsonl(out / "metrics.json", [json.dumps(result, indent=2)])
    _write_jsonl(out / "decisions.jsonl", (d.model_dump_json() for d in decisions))
    _write_jsonl(out / "trace.jsonl", (json.dumps(t, sort_keys=True) for t in trace))
    return out
