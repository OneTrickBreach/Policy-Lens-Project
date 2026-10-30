"""Assemble a case as a PARequest and write dev cases (B6.4; docs/specs/cases-splits.md).

Dev cases go to data/cases/dev/<partition>.jsonl. Holdout cases are never written from here:
a generation run a person starts outside Claude Code writes them, to the guarded path in
policylens.config (D-008).
"""

import json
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
    path = dev_path(partition, root)
    for c in cases:
        if c.split != "dev":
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
