"""Run a system over dev cases and score it (C7.2): decisions, metrics, provenance.

Dev only (D-008, PLAN.md §11.3). The holdouts are read twice, by a person, through
eval/holdout.py. Here, before anything is opened or written, the runner refuses:
- a path into a folder named "holdout", or a file whose name says holdout, for any input,
  the output folder or the run name;
- a file that is the holdout label file under another name (a hard link or a renamed
  path), by comparing file identity: os.stat reads the holdout file's metadata, never its
  contents;
- any case whose split isn't "dev".

Each label pool (gold, silver, adversarial) is scored on its own cases, the ones whose
`pool` it names, and must label every one of them. Every proportion carries its Wilson
interval.

A run writes `evals/results/<date>-<name>/`, and never over an existing run:
- config.json: the system, every input file with its SHA-256, the git commit and whether the
  tree had uncommitted changes, the red-flag leaves, models and prompt versions;
- decisions.jsonl: one Decision per case;
- trace.jsonl: per case, what the extraction call did (B1);
- metrics.json: per label pool.
"""

import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from policylens import config as paths
from policylens import decide
from policylens.baselines import b0_keywords, b1_naive, git_sha
from policylens.config import REPO_ROOT, RESULTS_DIR
from policylens.eval import metrics
from policylens.eval.derive import derive_outcomes
from policylens.eval.wilson import Proportion
from policylens.schemas import CriteriaTree, Decision, GoldLabel, PARequest

SYSTEMS = ("b0", "b1", "pipeline")
CALLS_PER_CASE = {"b0": 0, "b1": 1, "pipeline": 3}  # LLM extraction calls, before retries
POOLS = ("gold", "silver", "adversarial")  # PARequest.pool
# Letters, digits, '.', '_', '-'; not starting or ending with a dot (Windows drops a
# trailing one when it makes the folder).
_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?")
# The guarded label files, compared by identity (os.stat metadata), never read.
_GUARDED_FILES = (paths.GOLD_HOLDOUT, paths.SILVER_HOLDOUT)


@dataclass(frozen=True)
class Inputs:
    tree: Path
    cases: Sequence[Path]
    red_flags: Sequence[str]  # the tree's red-flag leaves (D-021); empty if it has none
    labels: Mapping[str, Path] = field(default_factory=dict)  # pool -> GoldLabel JSONL
    b0_rules: Path | None = None
    extraction_role: str = b1_naive.ROLE


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:  # either one doesn't exist
        return False


def refuse_holdout(path: Path) -> Path:
    """The path, if it is safe for a dev run; otherwise an error, before anything opens it."""
    # The guarded data is a folder named "holdout" (data/cases/holdout/) and files whose name
    # says holdout (data/gold/holdout.jsonl, silver_holdout.jsonl). Matching those, rather than
    # "holdout" anywhere in the path, leaves unrelated folders that happen to contain it alone.
    resolved = Path(path).resolve()
    named = "holdout" in resolved.name.lower() or any(
        part.lower() == "holdout" for part in resolved.parent.parts
    )
    if named or any(_same_file(resolved, guarded) for guarded in _GUARDED_FILES):
        raise PermissionError(
            f"{path}: the runner never reads or writes holdout data (D-008). Holdout reads go "
            "through eval/holdout.py, run by the evaluation steward."
        )
    return resolved


def red_flags_from_file(path: Path, tree_path: Path) -> list[str]:
    """The red-flag leaf IDs in Track A's `red_flags.vN.json` (PLAN.md section 7.4), refused
    when they were written for another version of the tree."""
    data = json.loads(refuse_holdout(path).read_text(encoding="utf-8"))
    tree = json.loads(refuse_holdout(tree_path).read_text(encoding="utf-8"))
    if data.get("tree_version") != tree.get("tree_version"):
        raise ValueError(
            f"{path} is for tree {data.get('tree_version')!r}, but the tree is "
            f"{tree.get('tree_version')!r}"
        )
    flags = data.get("red_flags")
    if not isinstance(flags, list) or not all(isinstance(f, str) and f for f in flags):
        raise ValueError(f"{path}: red_flags must be a list of leaf IDs")
    return flags


def _read_jsonl(path: Path, model):
    lines = refuse_holdout(path).read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]


def load(inputs: Inputs) -> tuple[CriteriaTree, list[PARequest], dict[str, list[GoldLabel]]]:
    if unknown := sorted(set(inputs.labels) - set(POOLS)):
        raise ValueError(f"label pools must be among {POOLS}, not {unknown}")
    flags = inputs.red_flags
    if isinstance(flags, str) or not all(isinstance(f, str) and f for f in flags):
        raise TypeError(f"red_flags must be a list of leaf IDs, not {flags!r}")
    tree = CriteriaTree.model_validate_json(refuse_holdout(inputs.tree).read_text(encoding="utf-8"))
    decide.check_red_flags(tree, flags)  # before any case is decided or any LLM call made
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


def default_pipeline(inputs: Inputs, client=None):
    """PolicyLens v0 on the pinned local models (Track C machine: GPU and weights)."""
    from policylens.pipeline import Pipeline
    from policylens.retrieval.dense import SentenceTransformerEmbedder
    from policylens.retrieval.hybrid import HybridRetriever
    from policylens.retrieval.rerank import CrossEncoderReranker
    from policylens.verify.nli import DebertaNLI

    retriever = HybridRetriever(SentenceTransformerEmbedder(), CrossEncoderReranker())
    return Pipeline(retriever, DebertaNLI(), role=inputs.extraction_role, client=client)


def decide_all(
    system: str,
    cases: Sequence[PARequest],
    tree: CriteriaTree,
    inputs: Inputs,
    *,
    client,
    commit,
    pipeline=None,
) -> tuple[list[Decision], list[dict]]:
    flags = inputs.red_flags
    if system == "pipeline":
        pipeline = pipeline or default_pipeline(inputs, client)
        results = pipeline.run(cases, tree, red_flags=flags, commit=commit)
        trace = [
            {
                "case_id": r.decision.case_id,
                "samples_failed": [s.failed for s in r.samples if s.failed],
                "problems": [p for s in r.samples for p in s.problems],
                "dropped_for": sorted({c for s in r.samples for c in s.dropped}),
                "unattributed": sum(s.unattributed for s in r.samples),
                "candidates_per_sample": [len(s.candidates) for s in r.samples],
                "rejected_by_stage_1": r.rejected,
                "sample_statuses": r.sample_statuses,
                "retrieval_agreement": r.agreement,
                "cached": [s.cached for s in r.samples],
            }
            for r in results
        ]
        return [r.decision for r in results], trace
    if system == "b0":
        if inputs.b0_rules is None:
            raise ValueError("B0 needs a rules file")
        ruleset = b0_keywords.load_rules(refuse_holdout(inputs.b0_rules))
        decisions = b0_keywords.run(cases, tree, ruleset, red_flags=flags, commit=commit)
        return decisions, [{"case_id": d.case_id} for d in decisions]
    if system == "b1":
        results = b1_naive.run(cases, tree, red_flags=flags, role=inputs.extraction_role,
                               client=client, commit=commit)  # fmt: skip
        trace = [
            {
                "case_id": r.decision.case_id,
                "failed": r.extraction.failed,
                "problems": r.extraction.problems,
                "dropped_for": sorted(r.extraction.dropped),
                "unattributed": r.extraction.unattributed,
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
    pool: str,
    decisions: Sequence[Decision],
    cases: Sequence[PARequest],
    tree: CriteriaTree,
    labels: Sequence[GoldLabel],
    *,
    red_flags: Sequence[str],
) -> dict:
    """Every implemented metric for one label pool, on that pool's cases only."""
    outcomes = derive_outcomes(tree, labels, red_flags=red_flags)
    in_pool = {c.case_id for c in cases if c.pool == pool}
    if stray := sorted(outcomes.keys() - in_pool):
        raise ValueError(f"{pool} labels for cases that aren't {pool}-pool cases: {stray[:3]}")
    if unlabeled := sorted(in_pool - outcomes.keys()):
        raise ValueError(f"{pool}-pool cases with no {pool} labels: {unlabeled[:3]}")
    mine = [d for d in decisions if d.case_id in in_pool]
    pool_cases = [c for c in cases if c.case_id in in_pool]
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


def _portable(path: Path) -> str:
    """The path as the record shows it: repo-relative with forward slashes when it can be."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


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
    pipeline=None,
) -> Path:
    """Decide every case, score every label pool, and write the run. Returns its folder.

    `pipeline` replaces PolicyLens's real models (tests pass fakes); B0 and B1 ignore it."""
    if not _NAME.fullmatch(name) or ".." in name:
        raise ValueError(f"run name {name!r}: letters, digits, '.', '_' and '-' only")
    now = now or datetime.now(UTC)
    out = refuse_holdout(Path(out_root) / f"{now.date().isoformat()}-{name}")
    if out.exists():
        raise FileExistsError(f"{out} exists; a run is never overwritten. Pick another name.")
    tree, cases, labels = load(inputs)
    commit = commit or git_sha()
    if system not in SYSTEMS:
        raise ValueError(f"unknown system {system!r}; the systems are {SYSTEMS}")
    decisions, trace = decide_all(system, cases, tree, inputs, client=client, commit=commit,
                                  pipeline=pipeline)  # fmt: skip
    files = [inputs.tree, *inputs.cases, *inputs.labels.values()]
    files += [inputs.b0_rules] if system == "b0" and inputs.b0_rules else []
    config = {
        "system": system,
        "name": name,
        "created_at": now.isoformat(),
        "git_sha": commit,
        "git_dirty": _dirty(),
        "tree_version": tree.tree_version,
        "red_flags": sorted(inputs.red_flags),
        "inputs": {_portable(p): _sha256(p) for p in files},
        "models": decisions[0].provenance.models,
        "prompt_versions": decisions[0].provenance.prompt_versions,
        "cases": len(cases),
    }
    result = {
        "system": system,
        "extraction_failures": sum(
            1 if t.get("failed") else len(t.get("samples_failed", [])) for t in trace
        ),
        "pools": {
            pool: score(pool, decisions, cases, tree, rows, red_flags=inputs.red_flags)
            for pool, rows in labels.items()
        },
    }
    out.mkdir(parents=True)
    _write_jsonl(out / "config.json", [json.dumps(config, indent=2)])
    _write_jsonl(out / "metrics.json", [json.dumps(result, indent=2)])
    _write_jsonl(out / "decisions.jsonl", (d.model_dump_json() for d in decisions))
    _write_jsonl(out / "trace.jsonl", (json.dumps(t, sort_keys=True) for t in trace))
    return out
