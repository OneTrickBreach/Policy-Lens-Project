"""Seeded, patient-level partition and pool assignment, stratified by red-flag branch (B6.4).

The draw runs once, after Synthea and before any note exists; its record is committed
(docs/specs/cases-splits.md).

    uv run python -m policylens.data.splits      # writes data/splits/assignment.v1.json
"""

import hashlib
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from policylens import config

SEED = 20261030
PARTITIONS = ("train", "validation", "dev-test", "holdout")
QUOTAS = {  # partition -> (gold, silver)
    "train": (0, 120),
    "validation": (40, 40),
    "dev-test": (40, 40),
    "holdout": (40, 200),
}
BRANCHES = ("red_flag", "uncomplicated")
FACTS = config.DATA_DIR / "synthea" / "output" / "facts.jsonl"
ASSIGNMENT = config.DATA_DIR / "splits" / "assignment.v1.json"


@dataclass(frozen=True)
class Assignment:
    patient_id: str
    case_id: str
    branch: str  # used for stratifying; never written to the committed record (D-008)
    partition: str
    pool: str  # gold | silver | spare
    order: int  # position within the partition

    @property
    def split(self) -> str:
        return "holdout" if self.partition == "holdout" else "dev"


def case_id(patient_id: str, seed: int = SEED, salt: str = "") -> str:
    digest = hashlib.sha256(f"{seed}:{patient_id}{salt}".encode()).hexdigest()
    return f"lbp-{digest[:10]}"


def _largest_remainder(total: int, weights: Sequence[int]) -> list[int]:
    s = sum(weights)
    raw = [total * w / s for w in weights]
    out = [int(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


def assign(patients: Sequence[tuple[str, str]], seed: int = SEED) -> list[Assignment]:
    """`patients` is (patient_id, branch) pairs. Returns one Assignment per patient."""
    ids = [p for p, _ in patients]
    if len(ids) != len(set(ids)):
        raise ValueError("patient IDs must be unique")
    needed = sum(g + s for g, s in QUOTAS.values())
    if len(ids) < needed:
        raise ValueError(f"{len(ids)} patients, {needed} needed")
    rng = random.Random(seed)
    totals = [sum(QUOTAS[p]) for p in PARTITIONS]
    by_branch = {b: sorted(p for p, br in patients if br == b) for b in BRANCHES}
    if set(br for _, br in patients) - set(BRANCHES):
        raise ValueError("unknown branch")
    # Deal each branch to the partitions in proportion to their totals (spares included).
    share = _largest_remainder(len(ids), totals)  # partition sizes including spares
    dealt: dict[str, dict[str, list[str]]] = {p: {} for p in PARTITIONS}
    branch_sizes = {b: len(v) for b, v in by_branch.items()}
    per_branch = {b: _largest_remainder(branch_sizes[b], share) for b in BRANCHES}
    for b in BRANCHES:
        pool = list(by_branch[b])
        rng.shuffle(pool)
        start = 0
        for p, k in zip(PARTITIONS, per_branch[b], strict=True):
            dealt[p][b] = pool[start : start + k]
            start += k
    out = []
    for p in PARTITIONS:
        gold_n, silver_n = QUOTAS[p]
        members = {b: dealt[p][b] for b in BRANCHES}
        size = sum(len(v) for v in members.values())
        if size < gold_n + silver_n:
            raise ValueError(f"{p}: {size} patients for {gold_n + silver_n} slots")
        # Gold, then silver, each stratified by branch in proportion to the patients left;
        # whatever remains of each branch is spare. Each branch's list is already shuffled.
        left = {b: list(members[b]) for b in BRANCHES}
        filled = []
        for label, n in (("gold", gold_n), ("silver", silver_n)):
            if n == 0:
                continue
            take = _largest_remainder(n, [len(left[b]) for b in BRANCHES])
            for b, k in zip(BRANCHES, take, strict=True):
                filled += [(pid, b, label) for pid in left[b][:k]]
                left[b] = left[b][k:]
        filled += [(pid, b, "spare") for b in BRANCHES for pid in left[b]]
        # A seeded shuffle, then a stable sort by pool, so order within a pool doesn't
        # group patients by branch.
        rank = {"gold": 0, "silver": 1, "spare": 2}
        rng.shuffle(filled)
        filled.sort(key=lambda x: rank[x[2]])  # stable: shuffled within each pool
        for i, (pid, b, label) in enumerate(filled):
            out.append(Assignment(pid, case_id(pid, seed), b, p, label, i))
    return out


def write(assignments: Sequence[Assignment], facts_sha256: str, path: Path = ASSIGNMENT,
          seed: int = SEED) -> Path:  # fmt: skip
    counts: dict[str, dict[str, int]] = {}
    for a in assignments:
        counts.setdefault(a.partition, {}).setdefault(a.pool, 0)
        counts[a.partition][a.pool] += 1
    record = {
        "version": 1,
        "seed": seed,
        "facts_sha256": facts_sha256,
        "quotas": {p: {"gold": g, "silver": s} for p, (g, s) in QUOTAS.items()},
        "counts": counts,
        "note": "Stratified by red-flag branch; the branch itself is not committed (it "
        "predicts holdout statuses, D-008).",
        "patients": [
            {k: v for k, v in a.__dict__.items() if k != "branch"}
            for a in sorted(assignments, key=lambda a: (a.partition, a.order))
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    return path


def load(path: Path = ASSIGNMENT) -> list[Assignment]:
    record = json.loads(path.read_text(encoding="utf-8"))
    return [Assignment(branch="", **row) for row in record["patients"]]


def main() -> None:
    raw = FACTS.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    assignments = assign([(r["patient_id"], r["branch"]) for r in rows])
    path = write(assignments, hashlib.sha256(raw).hexdigest())
    print(f"wrote {path.relative_to(config.REPO_ROOT)}: {len(assignments)} patients")


if __name__ == "__main__":
    main()
