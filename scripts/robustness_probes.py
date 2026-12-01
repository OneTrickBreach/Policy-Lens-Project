"""A12.1: robustness probes on validation (D-063, docs/specs/robustness.md).

    uv run python scripts/robustness_probes.py make
    uv run python scripts/run_eval.py b0 --tree data/criteria/criteria_tree.v1.json \\
        --cases .cache/probes/typos-v1/validation.jsonl --pool silver \\
        --silver .cache/probes/typos-v1/silver.jsonl \\
        --red-flags-file data/criteria/red_flags.v1.json \\
        --rules policylens/baselines/rules/b0_rules.v2.json --name b0-validation-silver-typos-v1
    uv run python scripts/robustness_probes.py compare \\
        --logged evals/results/2026-11-19-b0-validation-silver-d059 \\
        --arm evals/results/<date>-b0-validation-silver-null-v1 --arm ... \\
        --name robustness-b0-validation-silver

`make` writes each probe's cases and carried labels to .cache/probes/<probe>/ (git-ignored),
from the committed validation cases and labels. They come out byte for byte the same every
time, so they aren't committed.

`compare` checks each arm against the logged run it perturbs, then rescores both on the same
labels with the runner's own `score()`:
- **a probe arm** ran on `make`'s files: they are made again here and must hash to the files
  the arm recorded;
- **a resample arm** ran on the validation cases themselves with no cached extraction answer
  (its trace says so), which measures how far fresh samples alone move the pipeline;
- every arm has the logged run's system, tree, models, prompts, red flags, pools and plugin.

It writes evals/results/<date>-<name>/ (config.json, metrics.json): per arm, outcome flips,
criterion-status flips, approvals gained and lost, extraction calls made and cached, and the
full metric block next to the logged run's. Validation only: never dev-test, never the holdout.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from policylens.baselines import git_sha
from policylens.config import (
    CACHE_DIR,
    CASES_DEV_DIR,
    CRITERIA_DIR,
    GOLD_DEV,
    REPO_ROOT,
    SILVER_DEV,
)
from policylens.data import cases as case_io
from policylens.eval import runner
from policylens.eval.wilson import wilson
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree, Decision, GoldLabel, PARequest
from policylens.text import probes

PROBES_DIR = CACHE_DIR / "probes"
VALIDATION = CASES_DEV_DIR / "validation.jsonl"
TREE = CRITERIA_DIR / "criteria_tree.v1.json"
LABEL_FILES = {"gold": GOLD_DEV, "silver": SILVER_DEV}
RESAMPLE = "resample"
SAME = ("system", "tree_sha256", "models", "prompt_versions", "red_flags", "unblinded", "pools")
_PROBE_CASES = re.compile(r"\.cache/probes/([a-z0-9.-]+)/validation\.jsonl")


def _sha(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _lines(rows) -> str:
    return "".join(r.model_dump_json() + "\n" for r in rows)


def build(probe: str, cases: Sequence[PARequest], labels: Mapping[str, Sequence[GoldLabel]],
          seed: int = probes.SEED) -> tuple[str, dict[str, str], dict]:  # fmt: skip
    """`probe`'s cases and carried labels as JSONL text, and its counts."""
    counts, moved, out = Counter(), {}, []
    for c in cases:
        new, m = probes.perturb_case(c, probe, seed, counts)
        out.append(new)
        moved.update(m)
    texts = {}
    for pool, rows in labels.items():
        lc = Counter()
        texts[pool] = _lines(probes.carry_labels(rows, moved, lc))
        counts[f"{pool}_spans_carried"] = lc["spans_carried"]
        counts[f"{pool}_spans_quote_changed"] = lc["spans_quote_changed"]
    return _lines(out), texts, dict(sorted(counts.items()))


Labels = dict[str, list[GoldLabel]]  # pool -> labels


def sources(
    cases_path: Path = VALIDATION,
    label_files: Mapping[str, Path] = LABEL_FILES,
    validation: Path = VALIDATION,
) -> tuple[list[PARequest], Labels]:
    """The validation cases, and each pool's labels for them."""
    if not runner._same_file(runner.refuse_holdout(cases_path), validation):
        raise PermissionError(f"{cases_path}: the probes run on validation cases only (D-063)")
    cases = case_io.read_cases(cases_path)
    if wrong := sorted(c.case_id for c in cases if c.split != "dev"):
        raise PermissionError(f"cases outside the dev split, e.g. {wrong[:3]} (D-008)")
    ids = {c.case_id for c in cases}
    labels = {pool: [g for g in read_labels(runner.refuse_holdout(p)) if g.case_id in ids]
              for pool, p in label_files.items()}  # fmt: skip
    return cases, labels


def make(out: Path = PROBES_DIR, cases_path: Path = VALIDATION,
         label_files: Mapping[str, Path] = LABEL_FILES, validation: Path = VALIDATION,
         names: Sequence[str] = tuple(probes.PROBES)) -> dict[str, dict]:  # fmt: skip
    """Write each probe's files under `out/<probe>/`, with a PROBE.json record."""
    cases, labels = sources(cases_path, label_files, validation)
    made = {}
    for probe in names:
        case_text, label_texts, counts = build(probe, cases, labels)
        folder = runner.refuse_holdout(out / probe)
        folder.mkdir(parents=True, exist_ok=True)
        files = {"validation.jsonl": case_text}
        files.update({f"{p}.jsonl": t for p, t in label_texts.items()})
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        record = {
            "probe": probe, "seed": probes.SEED, "git_sha": git_sha(),
            "sources": {runner._portable(p): runner._sha256(p)
                        for p in [cases_path, *label_files.values()]},
            "files": {name: _sha(text) for name, text in files.items()},
            "cases": len(cases), "counts": counts,
        }  # fmt: skip
        (folder / "PROBE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8",
                                           newline="\n")  # fmt: skip
        made[probe] = record
    return made


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _run(folder: Path) -> tuple[dict, dict[str, Decision], list[dict]]:
    folder = runner.refuse_holdout(folder)
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    if config.get("git_dirty"):
        raise ValueError(f"{folder} was run from a dirty tree")
    decisions = {
        d["case_id"]: Decision.model_validate(d) for d in _jsonl(folder / "decisions.jsonl")
    }
    trace = _jsonl(folder / "trace.jsonl") if (folder / "trace.jsonl").is_file() else []
    return config, decisions, trace


def _calls(trace: Sequence[dict]) -> dict:
    cached = [bool(x) for t in trace for x in t.get("cached", [])]
    return {"calls": len(cached), "cached": sum(cached), "made": len(cached) - sum(cached)}


def _pools(config: Mapping, label_files: Mapping[str, Path] = LABEL_FILES) -> list[str]:
    """The run's pools: those it names, else those whose label file it read."""
    recorded = {runner._portable(p): pool for pool, p in label_files.items()}
    have = sorted(recorded[k] for k in config["inputs"] if k in recorded)
    return sorted(config["pools"]) or have


def _which(config: Mapping, validation: Path) -> str:
    """The arm's probe, from the case file it ran on; `resample` for the validation file."""
    own = runner._portable(validation)

    def a_case_file(k: str) -> bool:
        return (
            k == own or bool(_PROBE_CASES.fullmatch(k)) or ("/cases/" in k and k.endswith(".jsonl"))
        )

    keys = [k for k in config["inputs"] if a_case_file(k)]
    if len(keys) != 1:
        raise ValueError(f"{config['name']}: expected one case file, found {keys}")
    if m := _PROBE_CASES.fullmatch(keys[0]):
        if m.group(1) not in probes.PROBES:
            raise ValueError(f"{config['name']}: unknown probe {m.group(1)!r}")
        return m.group(1)
    if keys[0] == own and config["inputs"][own] == runner._sha256(validation):
        return RESAMPLE
    raise ValueError(f"{config['name']}: {keys[0]} is neither a probe's cases nor validation's")


def _flips(base: Mapping[str, Decision], arm: Mapping[str, Decision], ids: Sequence[str]) -> dict:
    if missing := sorted((set(ids) - base.keys()) | (set(ids) - arm.keys())):
        raise ValueError(f"cases with no decision in one of the two runs: {missing[:3]}")
    moves, by_leaf, statuses = Counter(), Counter(), 0
    for i in ids:
        a, b = base[i], arm[i]
        if a.outcome != b.outcome:
            moves[f"{a.outcome} -> {b.outcome}"] += 1
        sa = {r.criterion_id: r.status for r in a.criterion_results}
        sb = {r.criterion_id: r.status for r in b.criterion_results}
        if sa.keys() != sb.keys():
            raise ValueError(f"{i}: the two decisions rule on different criteria")
        statuses += len(sa)
        for leaf in sa:
            by_leaf[leaf] += sa[leaf] != sb[leaf]
    gained = sum(n for k, n in moves.items() if k.endswith("-> AUTO_APPROVE"))
    lost = sum(n for k, n in moves.items() if k.startswith("AUTO_APPROVE ->"))
    return {
        "outcome_flips": asdict(wilson(sum(moves.values()), len(ids))),
        "outcome_moves": dict(sorted(moves.items())),
        "approvals_gained": gained,
        "approvals_lost": lost,
        "status_flips": asdict(wilson(sum(by_leaf.values()), statuses)),
        "status_flips_by_criterion": dict(sorted(by_leaf.items())),
    }


def _tracked_changes() -> bool:
    """Whether a tracked file differs from the commit. The arms' own folders, new in
    evals/results/ and not yet committed, don't count: they are inputs here, hashed."""
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                         cwd=REPO_ROOT, capture_output=True, text=True, check=True)  # fmt: skip
    return bool(out.stdout.strip())


def _pooled_recall(block: Mapping) -> dict:
    r = block["evidence_recall"].values()
    return asdict(wilson(sum(x["successes"] for x in r), sum(x["n"] for x in r)))


def compare(
    logged: Path,
    arms: Sequence[Path],
    name: str,
    out_root: Path = runner.RESULTS_DIR,
    now: datetime | None = None,
    validation: Path = VALIDATION,
    label_files: Mapping[str, Path] = LABEL_FILES,
    tree_path: Path = TREE,
) -> Path:
    now = now or datetime.now(UTC)
    out = runner.refuse_holdout(Path(out_root) / f"{now.date().isoformat()}-{name}")
    if out.exists():
        raise FileExistsError(f"{out} exists; pick another name")
    base_cfg, base, base_trace = _run(logged)
    if base_cfg["inputs"].get(runner._portable(validation)) != runner._sha256(validation):
        raise ValueError(f"{logged} didn't run on today's validation cases")
    if base_cfg["inputs"].get(runner._portable(tree_path)) != runner._sha256(tree_path):
        raise ValueError(f"{logged} didn't run on today's tree")
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    pools = _pools(base_cfg, label_files)
    cases, labels = sources(validation, {p: label_files[p] for p in pools}, validation)
    red_flags, unblinded = base_cfg["red_flags"], base_cfg["unblinded"]

    def scored(decisions: Mapping[str, Decision], cs: Sequence[PARequest],
               ls: Mapping[str, Sequence[GoldLabel]]) -> dict:  # fmt: skip
        blocks = {}
        for pool in pools:
            mine = [c for c in cs if c.pool == pool]
            ids = {c.case_id for c in mine}
            blocks[pool] = runner.score(pool, list(decisions.values()), mine, tree,
                                        [g for g in ls[pool] if g.case_id in ids],
                                        red_flags=red_flags, unblinded=unblinded)  # fmt: skip
        return blocks

    # Every arm is checked before anything is scored.
    swapped = {runner._portable(validation), *(runner._portable(p) for p in label_files.values())}
    checked = {}
    for folder in arms:
        cfg, dec, trace = _run(folder)
        if diff := [k for k in (*SAME, "plugin") if cfg.get(k) != base_cfg.get(k)]:
            raise ValueError(f"{folder} differs from the logged run in {diff}")
        if other := [k for k, v in base_cfg["inputs"].items()
                     if k not in swapped and cfg["inputs"].get(k) != v]:  # fmt: skip
            raise ValueError(f"{folder} didn't run on the logged run's {other}")
        probe = _which(cfg, validation)
        if probe in checked:
            raise ValueError(f"two arms for {probe}")
        calls = _calls(trace)
        if probe == RESAMPLE:
            if cfg["system"] not in ("pipeline", "b1") or calls["cached"] or not calls["calls"]:
                raise ValueError(f"{folder}: a resample arm makes every extraction call fresh")
            arm_cases, arm_labels = cases, labels
        else:
            case_text, label_texts, _ = build(probe, cases, labels)
            key = f".cache/probes/{probe}/"
            want = {key + "validation.jsonl": _sha(case_text)}
            want.update({key + f"{p}.jsonl": _sha(label_texts[p]) for p in pools})
            if bad := [k for k, v in want.items() if cfg["inputs"].get(k) != v]:
                raise ValueError(f"{folder}: {bad} aren't the files `make` writes for {probe}")
            arm_cases = [PARequest.model_validate_json(x) for x in case_text.splitlines()]
            arm_labels = {p: [GoldLabel.model_validate_json(x) for x in label_texts[p].splitlines()]
                          for p in pools}  # fmt: skip
        checked[probe] = (folder, dec, calls, arm_cases, arm_labels)

    result = {"logged": {"scores": scored(base, cases, labels), "extraction": _calls(base_trace)},
              "arms": {}}  # fmt: skip
    record = {"logged": {"run": runner._portable(logged),
                         "decisions": runner._sha256(Path(logged) / "decisions.jsonl")},
              "arms": {}}  # fmt: skip
    ids = {p: [c.case_id for c in cases if c.pool == p] for p in pools}
    for probe, (folder, dec, calls, arm_cases, arm_labels) in checked.items():
        result["arms"][probe] = {
            "flips": {p: _flips(base, dec, ids[p]) for p in pools},
            "scores": scored(dec, arm_cases, arm_labels),
            "extraction": calls,
        }
        decisions_sha = runner._sha256(Path(folder) / "decisions.jsonl")
        record["arms"][probe] = {"run": runner._portable(folder), "decisions": decisions_sha}
    config = {
        "task": "A12.1: robustness probes on validation (D-063)",
        "created_at": now.isoformat(), "git_sha": git_sha(), "git_dirty": _tracked_changes(),
        "system": base_cfg["system"], "pools": pools, "seed": probes.SEED,
        "inputs": {runner._portable(p): runner._sha256(p)
                   for p in [tree_path, validation, *(label_files[q] for q in pools)]},
        "runs": record,
    }  # fmt: skip
    out.mkdir(parents=True)
    for fname, data in (("config.json", config), ("metrics.json", result)):
        (out / fname).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    _print(result, pools)
    print(f"written to {out}")
    return out


def _print(result: Mapping, pools: Sequence[str]) -> None:
    for pool in pools:
        b = result["logged"]["scores"][pool]
        print(f"\n{pool}: logged run, false approvals {b['false_approval_rate']['successes']}, "
              f"span validity {b['span_validity']['point']}, evidence recall "
              f"{_pooled_recall(b)['point']:.3f}")  # fmt: skip
        for probe, arm in result["arms"].items():
            f, s, x = arm["flips"][pool], arm["scores"][pool], arm["extraction"]
            o, st = f["outcome_flips"], f["status_flips"]
            print(f"  {probe:12s} outcomes {o['successes']}/{o['n']}"
                  f", statuses {st['successes']}/{st['n']}"
                  f", approvals +{f['approvals_gained']} -{f['approvals_lost']}"
                  f", false approvals {s['false_approval_rate']['successes']}"
                  f", span validity {s['span_validity']['point']}"
                  f", evidence recall {_pooled_recall(s)['point']:.3f}"
                  f", calls made {x['made']}/{x['calls']}")  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make", help="write each probe's cases and labels to .cache/probes/")
    m.add_argument("--probe", action="append", choices=sorted(probes.PROBES),
                   help="only these probes (default: all)")  # fmt: skip
    c = sub.add_parser("compare", help="compare probe runs with the logged run they perturb")
    c.add_argument("--logged", type=Path, required=True)
    c.add_argument("--arm", type=Path, action="append", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--out", type=Path, default=runner.RESULTS_DIR,
                   help="where to write it (default evals/results/)")  # fmt: skip
    a = p.parse_args(argv)
    if a.command == "make":
        for probe, rec in make(names=a.probe or tuple(probes.PROBES)).items():
            print(f"{probe}: {rec['cases']} cases, {json.dumps(rec['counts'])}")
        print(f"written to {PROBES_DIR}")
        return 0
    compare(a.logged, a.arm, a.name, out_root=a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
