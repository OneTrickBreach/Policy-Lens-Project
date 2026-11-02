"""The C8.4 retrieval ablation on dev cases (Track C machine: GPU and the pinned models).

    uv run python scripts/retrieval_ablation.py --tree data/criteria/criteria_tree.v1.json \\
        --cases data/cases/dev/<file>.jsonl --gold data/gold/dev.jsonl \\
        [--silver data/gold/silver_dev.jsonl] --name retrieval-ablation-dev

Gold-span recall@k for bm25, dense, hybrid, hybrid_rerank and hybrid_reordered, per
criterion, with Wilson CIs (hybrid_reordered holds hybrid's passages, so its recall is the
same). No LLM calls. Dev only: holdout paths are refused. A tree past v0 runs only once
Track A has frozen it (D-032). While D-033 stands, a run with gold labels passes
--unblinded <Track C's handle>. Results go to evals/results/<date>-<name>/.
"""

import argparse
import sys
from pathlib import Path

from policylens.eval import ablation, runner
from policylens.retrieval.hybrid import POOL, TOP_K, HybridRetriever


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tree", type=Path, required=True)
    p.add_argument("--cases", type=Path, nargs="+", required=True)
    p.add_argument("--gold", type=Path)
    p.add_argument("--silver", type=Path)
    p.add_argument(
        "--unblinded",
        action="append",
        default=[],
        metavar="HANDLE",
        help="an annotator who saw the generation manifests (D-033); repeatable",
    )
    p.add_argument("--k", type=int, default=TOP_K)
    p.add_argument("--pool", type=int, default=POOL)
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=runner.RESULTS_DIR)
    args = p.parse_args(argv)
    from policylens.retrieval.dense import SentenceTransformerEmbedder
    from policylens.retrieval.rerank import CrossEncoderReranker

    labels = {k: v for k, v in (("gold", args.gold), ("silver", args.silver)) if v}
    inputs = runner.Inputs(tree=args.tree, cases=args.cases, red_flags=(), labels=labels,
                           unblinded=args.unblinded)  # fmt: skip
    retriever = HybridRetriever(SentenceTransformerEmbedder(), CrossEncoderReranker(),
                                k=args.k, pool=args.pool)  # fmt: skip
    out = ablation.run(inputs, retriever, name=args.name, out_root=args.out)
    print(f"Wrote {out}")
    print((out / "metrics.json").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
