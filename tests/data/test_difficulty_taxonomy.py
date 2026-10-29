"""docs/difficulty-taxonomy.md must name exactly the schema's injections and roles, map roles
onto valid silver label values, and keep a template catalog that can split dev from holdout
by family (B5.2, PLAN.md §9.4)."""

import re
from typing import get_args

import pytest

from policylens.config import REPO_ROOT
from policylens.schemas import LabeledSpan, PlantedSpan

DOC = REPO_ROOT / "docs" / "difficulty-taxonomy.md"
CONCEPTS = {"CONS", "RF", "TX", "ORD"}


def _literal(model, field: str) -> set[str]:
    return set(get_args(model.model_fields[field].annotation))


def _section(text: str, title: str) -> str:
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert match, f"section '## {title}' missing from {DOC.name}"
    return match.group(1)


def _rows(section: str, pattern: str) -> list[tuple[str, ...]]:
    """Every body row of the section's first table, parsed. A row that doesn't parse fails
    the test rather than vanishing."""
    table = [ln for ln in section.splitlines() if ln.startswith("|")]
    assert len(table) > 2 and re.fullmatch(r"\|(?:-+\|)+", table[1]), "no table found"
    lines = table[2:]  # skip the header and its separator
    rows = [re.fullmatch(pattern, ln) for ln in lines]
    bad = [ln for ln, m in zip(lines, rows, strict=True) if m is None]
    assert not bad, f"unparseable table rows: {bad}"
    assert rows, "no table rows"
    return [m.groups() for m in rows]


@pytest.fixture(scope="module")
def text() -> str:
    return DOC.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def templates(text) -> list[tuple[str, ...]]:
    return _rows(
        _section(text, "Near-miss templates"),
        r"\| `([^`]+)` \| (\w+) \| `([^`]+)` \| [^|]+ \| [^|]+ \| ([A-Z]) \| (\w+) \| (\w+) \|",
    )


def test_injections_match_schema(text):
    rows = _rows(_section(text, "Injections"), r"\| `(\w+)` \| [^|]+ \| [^|]+ \| [^|]+ \|")
    assert {r[0] for r in rows} == _literal(PlantedSpan, "injection")
    assert len(rows) == len(_literal(PlantedSpan, "injection"))


def test_roles_and_silver_mapping_match_schema(text):
    rows = _rows(_section(text, "Roles"), r"\| `(\w+)` \| [^|]+ \| `(\w+)` \| `(\w+)` \|")
    assert {r[0] for r in rows} == _literal(PlantedSpan, "role")
    stances = _literal(LabeledSpan, "stance")
    supports = _literal(LabeledSpan, "support")
    for role, stance, support in rows:
        if role == "DISTRACTOR":  # never silver evidence
            assert (stance, support) == ("none", "none")
        else:
            assert stance in stances, f"{role}: stance {stance!r}"
            assert support in supports, f"{role}: support {support!r}"


def test_template_ids_unique_and_match_their_concept(templates):
    ids = [t[0] for t in templates]
    assert len(ids) == len(set(ids)), "template IDs must be unique"
    for tid, concept, *_ in templates:
        assert concept in CONCEPTS, f"{tid}: unknown concept {concept!r}"
        m = re.fullmatch(r"NM-([A-Z]+)-\d{2}|VD-\d{2}", tid)
        assert m, f"malformed template ID {tid}"
        assert (m.group(1) or "CONS") == concept, f"{tid} is filed under {concept}"


def test_gold_treatment_split_and_status_values(templates):
    for tid, _, _, gold, split, status in templates:
        assert gold in {"N", "R"}, f"{tid}: gold treatment {gold!r}"
        assert split in {"dev", "holdout"}, f"{tid}: split {split!r}"
        assert status in {"active", "retired"}, f"{tid}: status {status!r}"
        if tid.startswith("VD-"):  # a vague duration never establishes or refutes one
            assert gold == "N", tid


def test_each_family_sits_on_one_side(templates):
    sides: dict[str, set[str]] = {}
    for _, _, family, _, split, _ in templates:
        sides.setdefault(family, set()).add(split)
    split_families = {f: s for f, s in sides.items() if len(s) > 1}
    assert not split_families, f"families on both sides: {split_families}"


def test_every_concept_has_templates_on_both_sides(templates):
    # A concept with templates on one side only would leave the other side's near-misses
    # for it untested, or tempt the generator to reuse templates across the split.
    sides: dict[str, set[str]] = {}
    for _, concept, _, _, split, status in templates:
        if status == "active":
            sides.setdefault(concept, set()).add(split)
    assert set(sides) == CONCEPTS
    for concept, seen in sides.items():
        assert seen == {"dev", "holdout"}, f"{concept} has templates only in {seen}"
