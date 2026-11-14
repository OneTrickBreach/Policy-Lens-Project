"""Assemble a case as a PARequest and write dev cases (B6.4; docs/specs/cases-splits.md).

Dev cases go to data/cases/dev/<partition>.jsonl. Holdout cases go only to the guarded
directory in policylens.config, and only from a generation run a person starts outside Claude
Code (D-008, D-031): write_holdout_cases is called by nothing else, and tests pass tmp_path.
"""

import argparse
import hashlib
import json
import os
import re
from collections.abc import Sequence
from datetime import date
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
    """Merge holdout `cases` into the guarded holdout file (D-031)."""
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


def holdout_files(hold: Path | None = None, silver: Path = config.SILVER_HOLDOUT,
                  gold: Path = config.GOLD_HOLDOUT) -> list[Path]:  # fmt: skip
    """What `hash-holdout` covers: the holdout cases and generation records, and what is derived
    from them, its manifests and silver labels; and the gold holdout labels once the steward
    has sealed them (D-048), since read 1 opens only files the record lists. Paths come from
    config (D-008)."""
    hold = hold or holdout_path().parent
    files = [hold / "holdout.jsonl", hold / "generation.jsonl", hold / "manifests.jsonl", silver]
    return files + ([gold] if gold.exists() else [])


def write_holdout_hashes(files: Sequence[Path], out: Path = HOLDOUT_HASHES,
                         root: Path = config.REPO_ROOT, *, gold: Path = config.GOLD_HOLDOUT,
                         freeze_on: date | None = None) -> dict[str, str]:  # fmt: skip
    """Before the freeze, rewrite the record. At the freeze (`freeze_on`, B9.3) every file must
    match the record already, and the record gains the date. After it, the record only grows by
    the sealed gold labels (D-048): every file it lists must still match, and nothing else is
    added."""
    if missing := [p.name for p in files if not p.exists()]:
        raise SystemExit(f"no {missing} yet: rebuild the holdout and write its silver labels "
                         f"first")  # fmt: skip
    hashes = hash_files(files, root)
    record = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    old, frozen_on = record.get("files", {}), record.get("frozen_on")
    if freeze_on and frozen_on:
        raise SystemExit(f"refused: the holdout was frozen on {frozen_on} already")
    if freeze_on or frozen_on:
        if changed := sorted(p for p in old if hashes.get(p) != old[p]):
            raise SystemExit(f"refused: {changed} no longer match the freeze record; a frozen "
                             f"holdout file never changes (B9.3)")  # fmt: skip
        allowed = set() if freeze_on else {gold.relative_to(root).as_posix()}
        if added := sorted(hashes.keys() - old.keys() - allowed):
            raise SystemExit(
                f"refused: {added} aren't in the record; "
                + (
                    "run hash-holdout first, then freeze"
                    if freeze_on
                    else "after the freeze only the sealed gold labels are added"
                )
            )
        frozen_on = frozen_on or freeze_on.isoformat()
    record = {**record, "files": hashes, **({"frozen_on": frozen_on} if frozen_on else {})}
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")  # fmt: skip
    return hashes


# What a recorded re-freeze may change: the holdout silver labels and manifests, both derived
# from the frozen cases by the silver rules (B9.2). The cases and generation records never change.
REFREEZABLE = (config.SILVER_HOLDOUT, config.CASES_HOLDOUT_DIR / "manifests.jsonl")
DECISIONS_DIR = config.REPO_ROOT / "docs" / "decisions"
ACCEPTED = re.compile(r"^- \*\*Status:\*\* Accepted\b", re.M)


def refreeze_holdout(files: Sequence[Path], decision: str, on: date, out: Path = HOLDOUT_HASHES,
                     root: Path = config.REPO_ROOT, *, allowed: Sequence[Path] = REFREEZABLE,
                     decisions: Path = DECISIONS_DIR) -> dict:  # fmt: skip
    """A recorded re-freeze (B9.2, Track A Nov 7): after a person regenerates the holdout silver
    with fixed rules, record the new hashes of the `allowed` files under an accepted decision
    record. Every other frozen file must still match, nothing joins or leaves the record, and
    the record keeps each re-freeze's number, date and old and new hashes."""
    if not re.fullmatch(r"D-\d{3}", decision):
        raise SystemExit(f"refused: {decision!r} isn't a decision record number (D-NNN)")
    docs = sorted(decisions.glob(f"{decision}-*.md"))
    if not docs:
        raise SystemExit(f"refused: no decision record {decision} in {decisions.name}/")
    if not ACCEPTED.search(docs[0].read_text(encoding="utf-8")):
        raise SystemExit(f"refused: {docs[0].name} isn't Accepted")
    record = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    if not record.get("frozen_on"):
        raise SystemExit("refused: the holdout isn't frozen yet; freeze-holdout comes first")
    if any(r["decision"] == decision for r in record.get("refrozen", [])):
        raise SystemExit(f"refused: {decision} re-froze the holdout already")
    if missing := [p.name for p in files if not p.exists()]:
        raise SystemExit(f"refused: no {missing}")
    hashes, old = hash_files(files, root), record["files"]
    allow = {p.relative_to(root).as_posix() for p in allowed}
    if added := sorted(hashes.keys() - old.keys()):
        raise SystemExit(f"refused: {added} aren't in the freeze record")
    if gone := sorted(old.keys() - hashes.keys()):
        raise SystemExit(f"refused: {gone} are in the freeze record but weren't hashed")
    if changed := sorted(p for p in old if hashes[p] != old[p] and p not in allow):
        raise SystemExit(f"refused: {changed} no longer match the freeze record; only "
                         f"{sorted(allow)} may change in a re-freeze")  # fmt: skip
    redone = sorted(p for p in allow & old.keys() if hashes[p] != old[p])
    if not redone:
        raise SystemExit("refused: nothing to re-freeze; regenerate the holdout silver first")
    entry = {"decision": decision, "on": on.isoformat(),
             "files": {p: {"old": old[p], "new": hashes[p]} for p in redone}}  # fmt: skip
    record = {**record, "files": hashes, "refrozen": [*record.get("refrozen", []), entry]}
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")  # fmt: skip
    return entry


def main() -> None:
    """`hash-holdout`: write the SHA-256 of the holdout files and the silver labels and
    manifests derived from them (D-031); after the freeze, only add the sealed gold labels.
    `freeze-holdout`: check every file against the record and stamp the freeze date (B9.3).
    `refreeze-holdout --decision D-NNN`: record the regenerated holdout silver's new hashes
    under an accepted decision record (B9.2). All read the holdout, so a person runs them in
    their own terminal."""
    ap = argparse.ArgumentParser(description="Case files: hash and freeze the holdout (D-031)")
    ap.add_argument("cmd", choices=["hash-holdout", "freeze-holdout", "refreeze-holdout"])
    ap.add_argument("--decision", help="refreeze-holdout: the accepted decision record, D-NNN")
    a = ap.parse_args()
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("this reads the holdout: run it in your own terminal (D-031)")
    if (a.cmd == "refreeze-holdout") != bool(a.decision):
        raise SystemExit("--decision D-NNN goes with refreeze-holdout, and only with it")
    files = holdout_files()
    if a.cmd == "refreeze-holdout":
        entry = refreeze_holdout(files, a.decision, date.today())
        print(f"re-froze the holdout under {a.decision} on {entry['on']}: "
              f"{sorted(entry['files'])} changed; wrote "
              f"{HOLDOUT_HASHES.relative_to(config.REPO_ROOT)}")  # fmt: skip
        return
    freeze_on = date.today() if a.cmd == "freeze-holdout" else None
    hashes = write_holdout_hashes(files, freeze_on=freeze_on)
    gold = "with" if config.GOLD_HOLDOUT in files else "without"
    done = f"froze the holdout on {freeze_on}: " if freeze_on else ""
    print(
        f"{done}wrote {HOLDOUT_HASHES.relative_to(config.REPO_ROOT)} ({len(hashes)} files, "
        f"{gold} the gold holdout labels)"
    )


if __name__ == "__main__":
    main()
