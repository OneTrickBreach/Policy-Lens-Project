"""Run a system over dev cases and score it (C7.2): decisions, metrics, provenance.

Dev only (D-008, PLAN.md §11.3). The holdouts are read twice, by a person, through
eval/holdout.py. Here, before anything is opened or written, the runner refuses:
- a path into a folder named "holdout", or a file whose name says holdout, for any input,
  the output folder or the run name;
- a file that is the holdout label file under another name (a hard link or a renamed
  path), by comparing file identity: os.stat reads the holdout file's metadata, never its
  contents;
- any case whose split isn't "dev".

A tree past v0 must be the one Track A froze (D-032): `data/criteria/frozen.json` holds its
version with the same hash and red flags. v0 predates the freeze.

Each label pool (gold, silver, adversarial) is scored on its own cases, the ones whose
`pool` it names, and must label every one of them. Every proportion carries its Wilson
interval. Annotators named `unblinded` saw the generation manifests (D-033): a blind
annotator's spans are used before theirs, and each pool counts the labels still theirs.
B10.1's copies that the scored pool drops (data/gold/adversarial_dropped.json, Track B's
labels/adversarial_pool.py) are left out of any run with the adversarial pool, before anything
is decided, so they are neither run nor scored; the list is one of the run's inputs.

A run writes `evals/results/<date>-<name>/`, and never over an existing run:
- config.json: the system, every input file with its SHA-256, the git commit and whether the
  tree had uncommitted changes, the tree's hash and freeze date, the red-flag leaves, the
  unblinded annotators, models and prompt versions;
- decisions.jsonl: one Decision per case;
- trace.jsonl: per case, what the extraction calls did, its seconds and its cost;
- metrics.json: per label pool, plus cost and latency per case.
"""

import hashlib
import json
import os
import re
import subprocess
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from policylens import config as paths
from policylens import decide, repro
from policylens.baselines import b0_keywords, b1_naive, classical, git_sha
from policylens.config import REPO_ROOT, RESULTS_DIR
from policylens.eval import metrics
from policylens.eval.derive import derive_outcomes, resolve
from policylens.eval.wilson import Proportion
from policylens.labels import adversarial_pool
from policylens.llm import spend
from policylens.schemas import (
    CriteriaTree,
    Decision,
    GoldLabel,
    InjectionManifest,
    PARequest,
)

# "classical": card F3's classical row, Track B's model in Track C's hook (baselines/classical.py)
SYSTEMS = ("b0", "b1", "pipeline", "classical")
CALLS_PER_CASE = {"b0": 0, "b1": 1, "pipeline": 3, "classical": 0}  # LLM calls, before retries
POOLS = ("gold", "silver", "adversarial")  # PARequest.pool
# Letters, digits, '.', '_', '-'; not starting or ending with a dot (Windows drops a
# trailing one when it makes the folder).
_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?")
# The guarded label files, compared by identity (os.stat metadata), never read.
_GUARDED_FILES = (paths.GOLD_HOLDOUT, paths.SILVER_HOLDOUT)
FROZEN = paths.CRITERIA_DIR / "frozen.json"  # Track A's freeze record (D-032)


@dataclass(frozen=True)
class Inputs:
    tree: Path
    cases: Sequence[Path]
    red_flags: Sequence[str]  # the tree's red-flag leaves (D-021); empty if it has none
    labels: Mapping[str, Path] = field(default_factory=dict)  # pool -> GoldLabel JSONL
    b0_rules: Path | None = None
    extraction_role: str = b1_naive.ROLE
    unblinded: Sequence[str] = ()  # annotators who saw the generation manifests (D-033)
    frozen: Path = FROZEN
    # Track B's injection manifests, for the near-miss catch rate on the silver pool (C9.1)
    manifests: Path | None = None
    # Run only these pools' cases, and keep each label file to the run's cases (E9.3, WC2). So
    # a committed partition file and a committed label file are passed as they are, with no
    # hand-made subset: `--cases validation.jsonl --pool silver --silver silver_dev.jsonl`.
    pools: Sequence[str] = ()
    # Another row's model, by import path inside policylens (policylens/plugins.py), with an
    # optional file for its factory (its weights): card F3's classical system, and card F2's
    # stage-2 scorer in place of the pinned NLI model when the pipeline runs.
    classical: str | None = None
    classical_arg: Path | None = None
    scorer: str | None = None
    scorer_arg: Path | None = None
    # B10.1's scored pool: the copies a run with the adversarial pool leaves out (Track B's list)
    adversarial_dropped: Path = adversarial_pool.DROPPED_PATH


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


def check_frozen(tree: CriteriaTree, red_flags: Sequence[str] | None, path: Path) -> dict | None:
    """The tree's entry in Track A's freeze record, or None for v0, which predates the freeze
    (D-032). A later tree must hash to its version's entry and keep the red flags frozen with
    it, since the tree's hash doesn't cover them. `red_flags=None` is for a run that decides
    no outcome, such as the retrieval ablation: it uses none, so none are checked."""
    if tree.tree_version == "v0":
        return None
    path = refuse_holdout(path)
    frozen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    entry = frozen.get(tree.tree_version)
    if entry is None:
        raise ValueError(f"tree {tree.tree_version} isn't frozen: {path.name} has no entry "
                         "for it, and a tree past v0 runs only once frozen (D-032)")  # fmt: skip
    if entry["tree_sha256"] != decide.tree_sha256(tree):
        raise ValueError(f"this isn't the tree frozen as {tree.tree_version} on "
                         f"{entry['frozen_on']}: its hash differs (D-032)")  # fmt: skip
    if red_flags is not None and sorted(entry["red_flags"]) != sorted(red_flags):
        raise ValueError(f"red flags {sorted(red_flags)} aren't the ones frozen with "
                         f"{tree.tree_version}: {sorted(entry['red_flags'])}")  # fmt: skip
    return entry


def _read_jsonl(path: Path, model):
    lines = refuse_holdout(path).read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]


def load(
    inputs: Inputs, *, decides: bool = True
) -> tuple[CriteriaTree, list[PARequest], dict[str, list[GoldLabel]]]:
    """The tree, cases and labels, after every guard. `decides=False` is for a run that
    decides no outcome (the retrieval ablation), whose red flags aren't checked against the
    freeze."""
    tree, cases, labels, _, _ = _load(inputs, decides=decides)
    return tree, cases, labels


def adversarial_dropped(inputs: Inputs, cases: Sequence[PARequest]) -> set[str] | None:
    """The copy IDs the scored adversarial pool drops, for a run with that pool's labels or
    cases; None for any other run, which never reads the list. Without the list an adversarial
    run is refused, rather than scoring every copy (B10.1, docs/specs/adversarial-subset.md)."""
    if "adversarial" not in inputs.labels and not any(c.pool == "adversarial" for c in cases):
        return None
    path = refuse_holdout(inputs.adversarial_dropped)
    if not path.is_file():
        raise FileNotFoundError(
            f"{inputs.adversarial_dropped}: a run with the adversarial pool needs the scored "
            "pool's list (labels/adversarial_pool.py)"
        )
    return adversarial_pool.dropped(path)


def _load(inputs: Inputs, *, decides: bool = True):
    """`load`, plus each label file's (kept, read) counts when `inputs.pools` selects cases, and
    the copies an adversarial run left out (None for any other run)."""
    if unknown := sorted(set(inputs.labels) - set(POOLS)):
        raise ValueError(f"label pools must be among {POOLS}, not {unknown}")
    if isinstance(inputs.pools, str) or (unknown := sorted(set(inputs.pools) - set(POOLS))):
        raise ValueError(f"pools must be a list among {POOLS}, not {inputs.pools!r}")
    if inputs.pools and (extra := sorted(set(inputs.labels) - set(inputs.pools))):
        raise ValueError(f"{extra} labels were passed, but the run keeps only the "
                         f"{sorted(inputs.pools)} pool's cases")  # fmt: skip
    flags = inputs.red_flags
    if isinstance(flags, str) or not all(isinstance(f, str) and f for f in flags):
        raise TypeError(f"red_flags must be a list of leaf IDs, not {flags!r}")
    if isinstance(inputs.unblinded, str):
        raise TypeError(f"unblinded must be a list of annotators, not {inputs.unblinded!r}")
    tree = CriteriaTree.model_validate_json(refuse_holdout(inputs.tree).read_text(encoding="utf-8"))
    decide.check_red_flags(tree, flags)  # before any case is decided or any LLM call made
    check_frozen(tree, flags if decides else None, inputs.frozen)
    cases = [c for path in inputs.cases for c in _read_jsonl(path, PARequest)]
    if wrong := sorted(c.case_id for c in cases if c.split != "dev"):
        raise PermissionError(f"cases outside the dev split, e.g. {wrong[:3]}: refused (D-008)")
    if inputs.pools:
        cases = [c for c in cases if c.pool in inputs.pools]
    dropped = adversarial_dropped(inputs, cases)
    left_out = None
    if dropped is not None:
        # Before any label is read: the copies are neither run nor scored, and their labels
        # drop out with the other cases outside the run (counted in labels_kept with --pool).
        left_out = sorted(c.case_id for c in cases if c.case_id in dropped)
        cases = [c for c in cases if c.case_id not in dropped]
    if not cases:
        where = f" in pools {list(inputs.pools)}" if inputs.pools else ""
        raise ValueError(f"no cases to run{where}")
    ids = [c.case_id for c in cases]
    if dupes := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"case IDs appear twice: {dupes[:3]}")
    labels = {pool: _read_jsonl(path, GoldLabel) for pool, path in inputs.labels.items()}
    kept = None
    if inputs.pools:
        # Labels for cases outside this run (other partitions, other pools' files) are left
        # out, and counted. A label for a case in the run still has to match its pool: score()
        # refuses gold labels for a silver-pool case.
        run_ids = set(ids)
        kept = {pool: [sum(g.case_id in run_ids for g in rows), len(rows)]
                for pool, rows in labels.items()}  # fmt: skip
        labels = {pool: [g for g in rows if g.case_id in run_ids] for pool, rows in labels.items()}
    if dropped:  # without --pool too, where a dropped copy's labels would be refused as strays
        labels = {pool: [g for g in rows if g.case_id not in dropped]
                  for pool, rows in labels.items()}  # fmt: skip
    annotators = {g.annotator for rows in labels.values() for g in rows}
    if unknown := sorted(set(inputs.unblinded) - annotators):
        raise ValueError(f"unblinded annotators who labeled nothing here: {unknown}")
    return tree, cases, labels, kept, left_out


def default_pipeline(inputs: Inputs, client=None):
    """PolicyLens on the local models (Track C machine: GPU and weights). Stage 2 is D-056's
    verifier, or `inputs.scorer` (card F2's other rows) when one is named."""
    from policylens.pipeline import Pipeline
    from policylens.retrieval.dense import SentenceTransformerEmbedder
    from policylens.retrieval.hybrid import HybridRetriever
    from policylens.retrieval.rerank import CrossEncoderReranker
    from policylens.verify.nli import gating_nli, load_scorer

    nli = load_scorer(inputs.scorer, inputs.scorer_arg) if inputs.scorer else gating_nli()
    retriever = HybridRetriever(SentenceTransformerEmbedder(), CrossEncoderReranker())
    return Pipeline(retriever, nli, role=inputs.extraction_role, client=client)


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

    def spent() -> float:  # what paid calls have been charged so far (free calls cost $0)
        return spend.PROCESS_BUDGET.spent if client is None else getattr(client, "spent", 0.0)

    def per_case(decide_one) -> tuple[list, list[dict]]:
        """Each case's result, and its seconds and cost for the trace (C9.1)."""
        results, timing = [], []
        for case in cases:
            before, start = spent(), time.perf_counter()
            results.append(decide_one(case))
            timing.append({"seconds": round(time.perf_counter() - start, 3),
                           "cost_usd": spent() - before})  # fmt: skip
        return results, timing

    if system == "pipeline":
        pipeline = pipeline or default_pipeline(inputs, client)
        results, timing = per_case(
            lambda c: pipeline.decide_case(c, tree, red_flags=flags, commit=commit)
        )
        trace = [
            {
                **t,
                "case_id": r.decision.case_id,
                "samples_failed": [s.failed for s in r.samples if s.failed],
                "samples_retried": [s.retried for s in r.samples if s.retried],
                "problems": [p for s in r.samples for p in s.problems],
                "dropped_for": sorted({c for s in r.samples for c in s.dropped}),
                "unattributed": sum(s.unattributed for s in r.samples),
                "passages_read": [x for s in r.samples for x in s.resolved],
                "read_as_nothing": [x for s in r.samples for x in s.nothing],
                "candidates_per_sample": [len(s.candidates) for s in r.samples],
                "rejected_by_stage_1": r.rejected,
                "sample_statuses": r.sample_statuses,
                "retrieval_agreement": r.agreement,
                "cached": [s.cached for s in r.samples],
            }
            for r, t in zip(results, timing, strict=True)
        ]
        return [r.decision for r in results], trace
    if system == "b0":
        if inputs.b0_rules is None:
            raise ValueError("B0 needs a rules file")
        ruleset = b0_keywords.load_rules(refuse_holdout(inputs.b0_rules))
        decisions, timing = per_case(
            lambda c: b0_keywords.decide_case(c, tree, ruleset, red_flags=flags, commit=commit)
        )
        return decisions, [
            {"case_id": d.case_id, **t} for d, t in zip(decisions, timing, strict=True)
        ]
    if system == "classical":
        if inputs.classical is None:
            raise ValueError("the classical system needs its model: package.module:factory")
        model = classical.load(inputs.classical, inputs.classical_arg)
        decisions, timing = per_case(
            lambda c: classical.decide_case(c, tree, model, red_flags=flags, commit=commit)
        )
        return decisions, [
            {"case_id": d.case_id, **t} for d, t in zip(decisions, timing, strict=True)
        ]
    if system == "b1":
        results, timing = per_case(
            lambda c: b1_naive.decide_case(c, tree, red_flags=flags, commit=commit,
                                           role=inputs.extraction_role, client=client)
        )  # fmt: skip
        trace = [
            {
                **t,
                "case_id": r.decision.case_id,
                "failed": r.extraction.failed,
                "retried": r.extraction.retried,
                "problems": r.extraction.problems,
                "dropped_for": sorted(r.extraction.dropped),
                "unattributed": r.extraction.unattributed,
                "passages_read": r.extraction.resolved,
                "read_as_nothing": r.extraction.nothing,
                "candidates": len(r.extraction.candidates),
                "rejected_by_stage_1": r.rejected,
                "model": r.extraction.model,
                "cached": r.extraction.cached,
            }
            for r, t in zip(results, timing, strict=True)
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
    unblinded: Sequence[str] = (),
    manifests: Sequence[InjectionManifest] = (),
) -> dict:
    """Every §11.1 metric for one label pool, on that pool's cases only. With `unblinded`, it
    also counts the resolved labels that are still an unblinded annotator's, because no blind
    one labeled that criterion (D-033). The near-miss catch rate needs `manifests`, and only
    the silver pool has them."""
    outcomes = derive_outcomes(tree, labels, red_flags=red_flags)
    in_pool = {c.case_id for c in cases if c.pool == pool}
    if stray := sorted(outcomes.keys() - in_pool):
        raise ValueError(f"{pool} labels for cases that aren't {pool}-pool cases: {stray[:3]}")
    if unlabeled := sorted(in_pool - outcomes.keys()):
        raise ValueError(f"{pool}-pool cases with no {pool} labels: {unlabeled[:3]}")
    mine = [d for d in decisions if d.case_id in in_pool]
    pool_cases = [c for c in cases if c.case_id in in_pool]
    recall = metrics.evidence_recall(mine, labels, pool_cases, unblinded=unblinded)
    block = {
        "cases": len(outcomes),
        "gold_outcomes": dict(sorted(Counter(outcomes.values()).items())),
        "system_outcomes": dict(sorted(Counter(d.outcome for d in mine).items())),
        "coverage": _proportion(metrics.coverage(mine, outcomes)),
        "false_approval_rate": _proportion(metrics.false_approval_rate(mine, outcomes)),
        "decision_accuracy": {
            k: _proportion(v) for k, v in metrics.decision_accuracy(mine, outcomes).items()
        },
        "evidence_recall": {k: _proportion(v) for k, v in recall.items()},
        "span_validity": _proportion(metrics.span_validity(mine, pool_cases)),
        "support_precision": _proportion(
            metrics.support_precision(mine, labels, pool_cases, unblinded=unblinded)
        ),
        "refuting_citation_precision": _proportion(
            metrics.refuting_citation_precision(mine, labels, pool_cases, unblinded=unblinded)
        ),
        "escalation_precision": _proportion(metrics.escalation_precision(mine, outcomes)),
        "red_flag_false_holds": _proportion(
            metrics.red_flag_false_holds(mine, labels, tree, red_flags=red_flags)
        ),
    }
    if manifests:
        planted = [m for m in manifests if m.case_id in in_pool]
        block["near_miss_catch_rate"] = _proportion(
            metrics.near_miss_catch_rate(mine, planted, pool_cases)
        )
        block["near_misses_planted"] = metrics.near_misses_planted(planted)
    if unblinded:
        resolved = resolve(labels, unblinded=unblinded).values()
        block["labels_from_unblinded"] = sum(g.annotator in unblinded for g in resolved)
    return block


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


def _plugin(system: str, inputs: Inputs) -> dict | None:
    """The other row's model this run loads, if any: its hook, import path and file."""
    if system == "classical" and inputs.classical:
        return {"hook": "classical", "spec": inputs.classical, "arg": inputs.classical_arg}
    if system == "pipeline" and inputs.scorer:
        return {"hook": "scorer", "spec": inputs.scorer, "arg": inputs.scorer_arg}
    return None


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
    replay: Mapping | None = None,
) -> Path:
    """Decide every case, score every label pool, and write the run. Returns its folder.

    `pipeline` replaces PolicyLens's real models (tests pass fakes); B0 and B1 ignore it.
    `replay` says the model outputs came from a recording, not the models: the recording's
    folder and digest go into config.json, so the run says what it was, and its
    `cost_and_latency` is the replay's, not the models'."""
    if not _NAME.fullmatch(name) or ".." in name:
        raise ValueError(f"run name {name!r}: letters, digits, '.', '_' and '-' only")
    now = now or datetime.now(UTC)
    out = refuse_holdout(Path(out_root) / f"{now.date().isoformat()}-{name}")
    if out.exists():
        raise FileExistsError(f"{out} exists; a run is never overwritten. Pick another name.")
    tree, cases, labels, kept, left_out = _load(inputs)
    manifests = _read_jsonl(inputs.manifests, InjectionManifest) if inputs.manifests else []
    frozen = check_frozen(tree, inputs.red_flags, inputs.frozen)  # load() refused a bad one
    commit = commit or git_sha()
    if system not in SYSTEMS:
        raise ValueError(f"unknown system {system!r}; the systems are {SYSTEMS}")
    seed = repro.seed_everything()
    decisions, trace = decide_all(system, cases, tree, inputs, client=client, commit=commit,
                                  pipeline=pipeline)  # fmt: skip
    files = [inputs.tree, *inputs.cases, *inputs.labels.values()]
    files += [inputs.manifests] if inputs.manifests else []
    files += [inputs.b0_rules] if system == "b0" and inputs.b0_rules else []
    plugin = _plugin(system, inputs)
    files += [plugin["arg"]] if plugin and plugin["arg"] else []
    files += [inputs.adversarial_dropped] if left_out is not None else []
    config = {
        "system": system,
        "name": name,
        "created_at": now.isoformat(),
        "git_sha": commit,
        "git_dirty": _dirty(),
        "tree_version": tree.tree_version,
        "tree_sha256": decide.tree_sha256(tree),
        "tree_frozen_on": frozen["frozen_on"] if frozen else None,
        "red_flags": sorted(inputs.red_flags),
        "unblinded": sorted(inputs.unblinded),
        "inputs": {_portable(p): _sha256(p) for p in files},
        "models": decisions[0].provenance.models,
        "prompt_versions": decisions[0].provenance.prompt_versions,
        "cases": len(cases),
        "pools": sorted(inputs.pools),
        "labels_kept": kept,  # per label pool: [labels for the run's cases, labels in the file]
        "seed": seed,
        "environment": repro.environment(),
        "replay": dict(replay) if replay else None,
    }
    if plugin:  # only when another row's model ran, so other runs' configs are unchanged
        config["plugin"] = {**plugin, "arg": _portable(plugin["arg"]) if plugin["arg"] else None}
    if left_out is not None:  # only with the adversarial pool, so other runs' configs are unchanged
        config["adversarial_dropped"] = left_out  # the listed copies this run left out
    result = {
        "system": system,
        "extraction_failures": sum(
            1 if t.get("failed") else len(t.get("samples_failed", [])) for t in trace
        ),
        # Calls sent again once after an unreadable or truncated answer (extract/spans.py).
        "extraction_retries": sum(
            1 if t.get("retried") else len(t.get("samples_retried", [])) for t in trace
        ),
        "pools": {
            pool: score(
                pool,
                decisions,
                cases,
                tree,
                rows,
                red_flags=inputs.red_flags,
                unblinded=inputs.unblinded,
                manifests=manifests if pool == "silver" else (),
            )
            for pool, rows in labels.items()
        },
        "cost_and_latency": metrics.cost_and_latency(trace, [c.case_id for c in cases]),
    }
    out.mkdir(parents=True)
    _write_jsonl(out / "config.json", [json.dumps(config, indent=2)])
    _write_jsonl(out / "metrics.json", [json.dumps(result, indent=2)])
    _write_jsonl(out / "decisions.jsonl", (d.model_dump_json() for d in decisions))
    _write_jsonl(out / "trace.jsonl", (json.dumps(t, sort_keys=True) for t in trace))
    return out
