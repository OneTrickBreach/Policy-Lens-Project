"""Two guards on the contract as a whole: no denial value anywhere (D-001), and no
unreviewed drift from the exported JSON Schemas (PLAN.md §7.3)."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel

from policylens.schemas import export

DENY_LIKE = ("DENY", "DENI", "REJECT", "NOT_CERTIFIED")


def enum_values(schema: object) -> list[str]:
    """Every value a JSON Schema allows through `enum` or `const`, at any depth."""
    out = []
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "enum":
                out += [v for v in value if isinstance(v, str)]
            elif key == "const" and isinstance(value, str):
                out.append(value)
            else:
                out += enum_values(value)
    elif isinstance(schema, list):
        for item in schema:
            out += enum_values(item)
    return out


def deny_like(models) -> list[str]:
    values = [v for m in models for v in enum_values(m.model_json_schema())]
    return sorted({v for v in values if any(bad in v.upper() for bad in DENY_LIKE)})


def test_no_schema_allows_a_denial_value():
    # Walks every Literal and Enum reachable from the exported models (D-001).
    assert deny_like(export.EXPORTED) == []
    # ...and the walk really reaches them, so the empty result above means something.
    seen = {v for m in export.EXPORTED for v in enum_values(m.model_json_schema())}
    assert {"AUTO_APPROVE", "NOT_DOCUMENTED", "judgment", "wrong_case", "NEAR_MISS"} <= seen


def test_the_denial_guard_catches_a_planted_value():
    class Verdict(Enum):
        OK = "ok"
        DENIED = "denied"

    class Bad(BaseModel):
        outcome: Literal["AUTO_APPROVE", "DENY"]
        nested: Verdict

    assert deny_like([Bad]) == ["DENY", "denied"]


def test_outcomes_are_exactly_the_three():
    from policylens.schemas import Outcome

    assert set(Outcome.__args__) == {"AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION"}


def test_exported_json_schemas_are_current():
    on_disk = {p.name: p.read_text(encoding="utf-8") for p in export.SCHEMA_DIR.glob("*.json")}
    assert on_disk == export.rendered(), (
        "The schemas changed. Run `uv run python -m policylens.schemas.export` and get the "
        "diff in docs/specs/schemas/ reviewed by every affected owner (PLAN.md §14)."
    )
