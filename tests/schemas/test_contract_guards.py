"""Two guards on the contract as a whole: no denial value anywhere (D-001), and no
unreviewed drift from the exported JSON Schemas (PLAN.md §7.3)."""

import importlib
import pkgutil
from enum import Enum
from typing import Literal, get_args, get_origin

from pydantic import BaseModel

from policylens import schemas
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


def everything_in_the_package():
    """Every model, enum and Literal alias defined in any module of policylens.schemas, so a
    new module (schemas/pas.py, say) is covered without anyone remembering to add it."""
    models, values = [], []
    for info in pkgutil.iter_modules(schemas.__path__):
        module = importlib.import_module(f"policylens.schemas.{info.name}")
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, BaseModel) and obj is not BaseModel:
                models.append(obj)
            elif isinstance(obj, type) and issubclass(obj, Enum):
                values += [m.value for m in obj] + [m.name for m in obj]
            elif get_origin(obj) is Literal:
                values += [a for a in get_args(obj) if isinstance(a, str)]
    return models, values


def test_no_schema_allows_a_denial_value():
    # D-001, as PLAN.md §7.3 states it: walk every Literal and Enum in policylens.schemas.
    models, values = everything_in_the_package()
    assert deny_like(models) == []
    assert [v for v in values if any(bad in v.upper() for bad in DENY_LIKE)] == []
    # ...and the walk really reaches them, so the empty results above mean something.
    seen = set(values) | {v for m in models for v in enum_values(m.model_json_schema())}
    assert {"AUTO_APPROVE", "NOT_DOCUMENTED", "judgment", "wrong_case", "NEAR_MISS"} <= seen
    assert len(models) >= len(export.EXPORTED)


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
