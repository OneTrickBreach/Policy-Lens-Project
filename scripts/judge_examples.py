"""Draw the judge's worked examples once, from silver-train, for card F2's prompt versions.

    uv run python scripts/judge_examples.py

Card F2, field 5: the foundation row's prompt versions carry 0, 3 or 6 examples "from
silver-train", never from a labeled partition. This draws six, two per label, from the
silver pairs of the train partition at the judge's context width (`support.F2_NEIGHBORS`),
built exactly as C10.3 builds its pairs (`train.verifier_data.silver_pairs`). Labels alternate
(ENTAILS, CONTRADICTS, NEITHER, ...) so the first three hold one of each.

The draw is seeded and the result is committed to `policylens/verify/judge_examples.v1.json`
with the hashes of what it was drawn from, so a prompt version's text never depends on data
read at run time and freezes with the row. Train only: never validation, dev-test or the
holdout (D-042). The chart text is synthetic.
"""

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, REPO_ROOT, SILVER_DEV
from policylens.data import cases as case_io
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree
from policylens.train.verifier_data import silver_pairs
from policylens.verify.judge import EXAMPLES_PATH
from policylens.verify.support import F2_NEIGHBORS

SEED = "judge-examples-v1"
PER_LABEL = 2
MAX_PASSAGE = 600  # characters: keeps a six-example prompt short
ORDER = ("entailment", "contradiction", "neutral")
NAMES = {"entailment": "ENTAILS", "contradiction": "CONTRADICTS", "neutral": "NEITHER"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def draw(pairs, seed: str = SEED, per_label: int = PER_LABEL) -> list[dict]:
    """`per_label` pairs of each label, labels alternating, from the short enough pairs."""
    rng = random.Random(seed)
    picked = {}
    for label in ORDER:
        pool = sorted((p for p in pairs if p.label == label and len(p.premise) <= MAX_PASSAGE),
                      key=lambda p: (p.case_id, p.criterion_id, p.premise))  # fmt: skip
        if len(pool) < per_label:
            raise ValueError(f"only {len(pool)} short {label} pairs in silver-train")
        picked[label] = rng.sample(pool, per_label)
    return [{"label": NAMES[label], "claim": picked[label][i].hypothesis,
             "passage": picked[label][i].premise, "case_id": picked[label][i].case_id,
             "criterion_id": picked[label][i].criterion_id}
            for i in range(per_label) for label in ORDER]  # fmt: skip


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=EXAMPLES_PATH)
    args = p.parse_args(argv)
    tree_path = CRITERIA_DIR / "criteria_tree.v1.json"
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    train_path = CASES_DEV_DIR / "train.jsonl"
    train = [c for c in case_io.read_cases(train_path) if c.pool == "silver"]
    pairs, _ = silver_pairs(train, read_labels(SILVER_DEV), tree, neighbors=F2_NEIGHBORS)
    out = {
        "version": SEED,
        "drawn_from": {
            Path(f).resolve().relative_to(REPO_ROOT).as_posix(): _sha(f)
            for f in (tree_path, train_path, SILVER_DEV)
        },  # fmt: skip
        "partition": "train",
        "neighbors": F2_NEIGHBORS,
        "seed": SEED,
        "examples": draw(pairs),
    }
    args.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                        newline="\n")  # fmt: skip
    print(f"{len(out['examples'])} examples from {len(pairs)} silver-train pairs -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
