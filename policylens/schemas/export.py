"""Export the contract's JSON Schemas to docs/specs/schemas/ (PLAN.md §7.3).

A test regenerates them and fails on any difference, so a schema change can't land without
its exported diff being reviewed. Run: `uv run python -m policylens.schemas.export`.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from policylens import schemas
from policylens.config import REPO_ROOT

SCHEMA_DIR = REPO_ROOT / "docs" / "specs" / "schemas"

# The top-level shapes that cross tracks or land on disk (PLAN.md §7.4).
EXPORTED: tuple[type[BaseModel], ...] = (
    schemas.PolicyManifest,
    schemas.Document,
    schemas.CriteriaTree,
    schemas.PARequest,
    schemas.InjectionManifest,
    schemas.GoldLabel,
    schemas.EvidenceCandidate,
    schemas.Evidence,
    schemas.RejectedCandidate,
    schemas.CriterionResult,
    schemas.Decision,
    schemas.PasClaimResponse,
)


def rendered() -> dict[str, str]:
    """File name → JSON text, exactly as written to disk."""
    out = {}
    for model in EXPORTED:
        schema = {"x-schema-version": schemas.SCHEMA_VERSION, **model.model_json_schema()}
        out[f"{model.__name__}.json"] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return out


def write(directory: Path = SCHEMA_DIR) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    for stale in directory.glob("*.json"):
        stale.unlink()
    paths = []
    for name, text in rendered().items():
        path = directory / name
        path.write_text(text, encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


if __name__ == "__main__":
    for path in write():
        print(path.relative_to(REPO_ROOT).as_posix())
