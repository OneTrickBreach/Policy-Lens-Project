"""The C8.4 retrieval ablation: bm25 vs dense vs hybrid vs hybrid+rerank, on dev.

For each mode, gold-span recall@k per criterion (eval/metrics.py `retrieval_recall`), plus
the BM25-versus-dense agreement. Dev only, through the runner's loader and guards: holdout
inputs and outputs are refused, and a run is never overwritten (runner.py). Each label pool
is scored on its own cases. Writes evals/results/<date>-<name>/{config,metrics}.json.
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from policylens.baselines import git_sha
from policylens.config import RESULTS_DIR
from policylens.eval import metrics, runner
from policylens.retrieval.hybrid import MODES, HybridRetriever


def run(
    inputs: runner.Inputs,
    retriever: HybridRetriever,
    *,
    name: str,
    modes: Sequence[str] = MODES,
    out_root: Path = RESULTS_DIR,
    commit: str | None = None,
    now: datetime | None = None,
) -> Path:
    if not runner._NAME.fullmatch(name):
        raise ValueError(f"run name {name!r}: letters, digits, '.', '_' and '-' only")
    if unknown := sorted(set(modes) - set(MODES)):
        raise ValueError(f"unknown retrieval modes {unknown}; the modes are {MODES}")
    now = now or datetime.now(UTC)
    out = runner.refuse_holdout(Path(out_root) / f"{now.date().isoformat()}-{name}")
    if out.exists():
        raise FileExistsError(f"{out} exists; a run is never overwritten. Pick another name.")
    tree, cases, labels = runner.load(inputs, decides=False)
    by_mode = {mode: {c.case_id: retriever.retrieve(c, tree, mode) for c in cases}
               for mode in modes}  # fmt: skip
    first = next(iter(by_mode.values()))
    agreements = [a for r in first.values() for a in r.agreement.values()]
    pools = {}
    for pool, rows in labels.items():
        own = [c for c in cases if c.pool == pool]
        ids = {c.case_id for c in own}
        if stray := sorted({g.case_id for g in rows} - ids):
            raise ValueError(f"{pool} labels for cases that aren't {pool}-pool cases: {stray[:3]}")
        pools[pool] = {
            mode: {
                cid: runner._proportion(p)
                for cid, p in metrics.retrieval_recall(
                    {i: r.hits for i, r in found.items() if i in ids},
                    rows,
                    own,
                    unblinded=inputs.unblinded,
                ).items()
            }
            for mode, found in by_mode.items()
        }
    config = {
        "name": name,
        "created_at": now.isoformat(),
        "git_sha": commit or git_sha(),
        "git_dirty": runner._dirty(),
        "tree_version": tree.tree_version,
        "unblinded": sorted(inputs.unblinded),
        "retriever": retriever.name,
        "k": retriever.k,
        "pool": retriever.pool,
        "modes": list(modes),
        "inputs": {runner._portable(p): runner._sha256(p)
                   for p in [inputs.tree, *inputs.cases, *inputs.labels.values()]},
        "cases": len(cases),
    }  # fmt: skip
    result = {
        "recall_at_k": pools,
        "bm25_dense_agreement_mean": sum(agreements) / len(agreements) if agreements else None,
    }
    out.mkdir(parents=True)
    runner._write_jsonl(out / "config.json", [json.dumps(config, indent=2)])
    runner._write_jsonl(out / "metrics.json", [json.dumps(result, indent=2)])
    return out
