"""docs/difficulty-taxonomy.md must name exactly the schema's injections and roles, map roles
onto valid silver label values, and keep a template catalog that splits the four partitions
by family (B5.2; PLAN.md §9.4; experiment cards, "Partitions")."""

import re
from typing import get_args

import pytest

from policylens.config import REPO_ROOT
from policylens.schemas import LabeledSpan, PlantedSpan

DOC = REPO_ROOT / "docs" / "difficulty-taxonomy.md"
CONCEPTS = {"CONS", "RF", "TX", "ORD", "ANY"}  # ANY: negation cue patterns
PARTITIONS = {"train", "validation", "dev-test", "holdout"}
SLICE_PARTITIONS = {"dev-test", "holdout"}
PREFIX_CONCEPT = {"VD": "CONS", "NEG": "ANY", "CMP": "RF"}  # NM-<concept>-NN names its own
ROW = re.compile(
    r"\| `(?P<id>[^`]+)` \| (?P<concept>\w+) \| `(?P<family>[^`]+)` \| [^|]+ "
    r"\| (?P<requires>[^|]+) \| (?P<gold>\w) \| (?P<partition>[\w-]+) \| (?P<status>\w+) \|"
)


def _literal(model, field: str) -> set[str]:
    return set(get_args(model.model_fields[field].annotation))


def _section(text: str, title: str) -> str:
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert match, f"section '## {title}' missing from {DOC.name}"
    return match.group(1)


def _rows(section: str, pattern: str | re.Pattern) -> list[re.Match]:
    """Every body row of the section's table (every `|` line), parsed. A row that doesn't
    parse fails the test rather than vanishing."""
    table = [ln for ln in section.splitlines() if ln.startswith("|")]
    assert len(table) > 2 and re.fullmatch(r"\|(?:-+\|)+", table[1]), "no table found"
    lines = table[2:]  # skip the header and its separator
    rows = [re.fullmatch(pattern, ln) for ln in lines]
    bad = [ln for ln, m in zip(lines, rows, strict=True) if m is None]
    assert not bad, f"unparseable table rows: {bad}"
    return rows


def _kind(tid: str) -> str:
    return tid.split("-")[0]


@pytest.fixture(scope="module")
def text() -> str:
    return DOC.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def templates(text) -> list[dict[str, str]]:
    rows = [m.groupdict() for m in _rows(_section(text, "Templates"), ROW)]
    return [{k: v.strip() for k, v in r.items()} for r in rows]


@pytest.fixture(scope="module")
def active(templates) -> list[dict[str, str]]:
    return [t for t in templates if t["status"] == "active"]


def test_injections_match_schema(text):
    rows = _rows(_section(text, "Injections"), r"\| `(\w+)` \| [^|]+ \| [^|]+ \| [^|]+ \|")
    documented = [m.group(1) for m in rows]
    assert sorted(documented) == sorted(_literal(PlantedSpan, "injection"))


def test_roles_and_silver_mapping_match_schema(text):
    rows = _rows(_section(text, "Roles"), r"\| `(\w+)` \| [^|]+ \| `(\w+)` \| `(\w+)` \|")
    assert sorted(m.group(1) for m in rows) == sorted(_literal(PlantedSpan, "role"))
    stances, supports = _literal(LabeledSpan, "stance"), _literal(LabeledSpan, "support")
    for role, stance, support in (m.groups() for m in rows):
        if role == "DISTRACTOR":  # never silver evidence
            assert (stance, support) == ("none", "none")
        else:
            assert stance in stances, f"{role}: stance {stance!r}"
            assert support in supports, f"{role}: support {support!r}"


def test_partition_table_names_the_four_partitions(text):
    rows = _rows(_section(text, "Partitions"), r"\| ([\w-]+) \| [^|]+ \| [^|]+ \| [^|]+ \|")
    assert {m.group(1) for m in rows} == PARTITIONS


def test_template_ids_unique_and_match_their_concept(templates):
    ids = [t["id"] for t in templates]
    assert len(ids) == len(set(ids)), "template IDs must be unique"
    for t in templates:
        m = re.fullmatch(r"NM-([A-Z]+)-\d{2}|(VD|NEG|CMP)-\d{2}", t["id"])
        assert m, f"malformed template ID {t['id']}"
        expected = m.group(1) or PREFIX_CONCEPT[m.group(2)]
        assert t["concept"] in CONCEPTS, f"{t['id']}: unknown concept {t['concept']!r}"
        assert t["concept"] == expected, f"{t['id']} is filed under {t['concept']}"


def test_values_are_from_their_vocabularies(templates):
    for t in templates:
        assert t["gold"] in {"N", "R", "S"}, f"{t['id']}: gold treatment {t['gold']!r}"
        assert t["partition"] in PARTITIONS, f"{t['id']}: partition {t['partition']!r}"
        assert t["status"] in {"active", "retired"}, f"{t['id']}: status {t['status']!r}"


def test_every_template_names_a_consistent_state(templates):
    # The required state is what keeps the note consistent with the record: no "any".
    for t in templates:
        req = t["requires"]
        assert req.startswith(("record:", "document")), f"{t['id']}: requires {req!r}"
        state = req.removeprefix("record:").strip().lower()
        assert state and not re.match(r"any\b", state), f"{t['id']}: {req!r} names no state"


def test_gold_treatment_fits_the_template_kind(templates):
    for t in templates:
        kind, gold = _kind(t["id"]), t["gold"]
        if kind == "VD":  # a vague duration never establishes or refutes one
            assert gold == "N", t["id"]
        if kind == "NEG":  # a negation template phrases a refutation
            assert gold == "R", t["id"]
        if gold == "S":  # only the red-flag-present half of a compound negation supports
            assert kind == "CMP", t["id"]


def test_compound_negation_only_in_slice_partitions_and_both_directions(active):
    cmp = [t for t in active if _kind(t["id"]) == "CMP"]
    assert {t["partition"] for t in cmp} <= SLICE_PARTITIONS
    for part in SLICE_PARTITIONS:
        golds = {t["gold"] for t in cmp if t["partition"] == part}
        assert golds == {"R", "S"}, f"{part}: compound negation needs both directions"


def test_each_family_sits_in_one_partition(templates):
    seen: dict[str, set[str]] = {}
    for t in templates:
        seen.setdefault(t["family"], set()).add(t["partition"])
    spread = {f: p for f, p in seen.items() if len(p) > 1}
    assert not spread, f"families in more than one partition: {spread}"


def test_each_kind_has_two_active_templates_per_partition(active):
    # One template per partition would make that partition's rate test a single pattern.
    count: dict[tuple[str, str], int] = {}
    for t in active:
        key = (_kind(t["id"]), t["partition"])
        count[key] = count.get(key, 0) + 1
    for kind in ("NM", "VD", "NEG"):
        for part in PARTITIONS:
            assert count.get((kind, part), 0) >= 2, (
                f"{kind} in {part}: {count.get((kind, part), 0)}"
            )


def test_concept_coverage(active):
    # Conservative care and red flags need near-misses in every partition; treatment and
    # order templates are needed at least where the slices are scored.
    where: dict[str, set[str]] = {}
    for t in active:
        where.setdefault(t["concept"], set()).add(t["partition"])
    assert where["CONS"] == PARTITIONS
    assert where["RF"] == PARTITIONS
    assert where["TX"] >= SLICE_PARTITIONS
    assert where["ORD"] >= SLICE_PARTITIONS
