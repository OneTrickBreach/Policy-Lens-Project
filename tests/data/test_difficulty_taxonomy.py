"""docs/difficulty-taxonomy.md must name exactly the schema's injections and roles, and its
near-miss template catalog must be usable for template-disjoint splits (B5.2, PLAN.md §9.4)."""

import re
from typing import get_args

from policylens.config import REPO_ROOT
from policylens.schemas import PlantedSpan

DOC = REPO_ROOT / "docs" / "difficulty-taxonomy.md"


def _section(text: str, title: str) -> str:
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert match, f"section '## {title}' missing from {DOC.name}"
    return match.group(1)


def _first_column(section: str) -> list[str]:
    """Backticked names in the first column of a markdown table."""
    return re.findall(r"^\| `([^`]+)` \|", section, re.M)


def _templates(text: str) -> list[tuple[str, str, str]]:
    rows = re.findall(
        r"^\| `([^`]+)` \| (\w+) \| .+ \| (\w+) \|$", _section(text, "Near-miss templates"), re.M
    )
    assert rows, "no template rows parsed"
    return rows


def test_injections_match_schema():
    text = DOC.read_text(encoding="utf-8")
    documented = _first_column(_section(text, "Injections"))
    schema = get_args(PlantedSpan.model_fields["injection"].annotation)
    assert sorted(documented) == sorted(schema)


def test_roles_match_schema():
    text = DOC.read_text(encoding="utf-8")
    documented = _first_column(_section(text, "Roles"))
    schema = get_args(PlantedSpan.model_fields["role"].annotation)
    assert sorted(documented) == sorted(schema)


def test_template_ids_unique_and_well_formed():
    ids = [tid for tid, _, _ in _templates(DOC.read_text(encoding="utf-8"))]
    assert len(ids) == len(set(ids)), "template IDs must be unique"
    for tid in ids:
        assert re.fullmatch(r"(NM-[A-Z]+|VD)-\d{2}", tid), tid


def test_every_template_has_one_split():
    for tid, _, split in _templates(DOC.read_text(encoding="utf-8")):
        assert split in {"dev", "holdout"}, f"{tid}: split {split!r}"


def test_every_concept_has_templates_on_both_sides():
    # A concept with templates on one side only would make that side's near-misses
    # untestable, or force the generator to reuse templates across the split.
    sides: dict[str, set[str]] = {}
    for _, concept, split in _templates(DOC.read_text(encoding="utf-8")):
        sides.setdefault(concept, set()).add(split)
    assert sides
    for concept, seen in sides.items():
        assert seen == {"dev", "holdout"}, f"{concept} has templates only in {seen}"
