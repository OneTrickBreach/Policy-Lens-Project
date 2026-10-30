"""Assemble a case as a PARequest and write dev cases (B6.4; docs/specs/cases-splits.md).

Dev cases go to data/cases/dev/<partition>.jsonl. Holdout cases go only to the guarded
directory in policylens.config, and only from a generation run a person starts outside Claude
Code (D-008, D-029): write_holdout_cases is called by nothing else, and tests pass tmp_path.
"""

import argparse
import hashlib
import json
import os
from collections.abc import Sequence
from pathlib import Path

from policylens import config
from policylens.data.splits import Assignment
from policylens.data.synthea.cohort import PatientFacts
from policylens.schemas import Document, PARequest

PROCEDURE = "lumbar_spine_mri"


def build_case(a: Assignment, facts: PatientFacts, documents: Sequence[Document],
               generator: dict[str, str]) -> PARequest:  # fmt: skip
    if a.patient_id != facts.patient_id:
        raise ValueError(f"{a.case_id}: assignment and facts name different patients")
    if a.pool not in ("gold", "silver"):
        raise ValueError(f"{a.case_id}: a {a.pool} slot is not a case until it replaces one")
    return PARequest(
        case_id=a.case_id,
        patient_id=a.patient_id,
        pool=a.pool,
        split=a.split,
        procedure=PROCEDURE,
        requested_on=facts.requested_on,
        documents=list(documents),
        generator=dict(generator),
    )


def dev_path(partition: str, root: Path = config.CASES_DEV_DIR) -> Path:
    if partition == "holdout":
        raise ValueError("holdout cases are never written from here (D-008)")
    return root / f"{partition}.jsonl"


def write_dev_cases(partition: str, cases: Sequence[PARequest],
                    root: Path = config.CASES_DEV_DIR) -> Path:  # fmt: skip
    """Merge `cases` into the partition's file, one case per line, sorted by case ID."""
    return _merge(dev_path(partition, root), cases, "dev")


def holdout_path(root: Path = config.CASES_HOLDOUT_DIR) -> Path:
    return root / "holdout.jsonl"


def write_holdout_cases(cases: Sequence[PARequest],
                        root: Path = config.CASES_HOLDOUT_DIR) -> Path:  # fmt: skip
    """Merge holdout `cases` into the guarded holdout file (D-029)."""
    return _merge(holdout_path(root), cases, "holdout")


def _merge(path: Path, cases: Sequence[PARequest], split: str) -> Path:
    for c in cases:
        if c.split != split:
            raise ValueError(f"{c.case_id} is a {c.split} case")
    existing: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            existing[json.loads(line)["case_id"]] = line
    for c in cases:
        existing[c.case_id] = c.model_dump_json()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(existing[k] + "\n" for k in sorted(existing)), encoding="utf-8",
                    newline="\n")  # fmt: skip
    return path


def read_cases(path: Path) -> list[PARequest]:
    return [PARequest.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines() if line]  # fmt: skip


HOLDOUT_HASHES = config.DATA_DIR / "splits" / "holdout_hashes.v1.json"


def hash_files(paths: Sequence[Path], root: Path = config.REPO_ROOT) -> dict[str, str]:
    """{repo-relative path: SHA-256} of each file."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths}  # fmt: skip


def main() -> None:
    """`hash-holdout`: write the holdout files' SHA-256 for the commit that precedes the freeze
    (D-029). It reads the holdout, so a person runs it in their own terminal."""
    ap = argparse.ArgumentParser(description="Case files: hash the holdout (D-029)")
    ap.add_argument("cmd", choices=["hash-holdout"])
    ap.parse_args()
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("this reads the holdout: run it in your own terminal (D-029)")
    hold = holdout_path().parent
    files = [holdout_path(), hold / "generation.jsonl"]
    missing = [p.name for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"no {missing} yet: generate the holdout first")
    hashes = hash_files(files)
    HOLDOUT_HASHES.write_text(json.dumps({"files": hashes}, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8", newline="\n")  # fmt: skip
    print(f"wrote {HOLDOUT_HASHES.relative_to(config.REPO_ROOT)} ({len(hashes)} files)")


if __name__ == "__main__":
    main()
