"""B11.1: stratified tables on dev, by difficulty type and synthetic subgroup.

Each table splits one measured outcome per pair (caught, disagreed, recalled) by a factor of the
model card's (Week 9): the patient's age band, sex and red flag; the evidence's location; and the
difficulty the generator planted. Race isn't measurable: the synthetic patients carry none.

- **Subgroups** come from the case: age and sex from the rendered `Patient` line, the red flag
  from the settled gold labels of the three red-flag leaves.
- **Difficulty** comes from the injection manifest (`docs/difficulty-taxonomy.md`):
  - a planted near-miss has its template's injection and family;
  - a gold span has the injection of the planted span it matches (by `metrics._recovered`, either
    way round, as card F2's comparison matches near-misses), or `unplanted` when it matches none.
- **Each group** reports its pairs and cases, a Wilson 95% interval per row, and `small` when it
  has fewer than `SMALL` pairs. The groups overlap and share cases, so they describe; they don't
  test.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict

from policylens.data.notes import templates
from policylens.eval import metrics
from policylens.eval.wilson import wilson

SMALL = 10  # pairs; a group under this is marked small
OLDER = 65  # the age band's line: 65+ against under 65
RED_FLAGS = ("C4.rf_trauma", "C5.rf_cancer_infection", "C6.rf_neurologic")
UNPLANTED = "unplanted"
_PATIENT = re.compile(r"Patient: (\d+)-year-old (\w+)\.\s*")


def age_sex(case) -> tuple[int, str]:
    """The patient's age at the request and sex, from the rendered Patient resource."""
    doc = next(d for d in case.documents
               if d.kind == "fhir_resource" and d.source.startswith("Patient"))  # fmt: skip
    m = _PATIENT.fullmatch(doc.text)
    if m is None:
        raise ValueError(f"{case.case_id}: the Patient line doesn't give an age and sex")
    return int(m.group(1)), m.group(2)


def age_band(age: int) -> str:
    return f"{OLDER}+" if age >= OLDER else f"under {OLDER}"


def red_flag(labels: Mapping[tuple[str, str], object], case_id: str) -> str:
    """`present` when a red-flag leaf is MET in gold, `doubtful` when one is NEEDS_JUDGMENT
    and none is MET, else `absent`."""
    statuses = {labels[(case_id, leaf)].status for leaf in RED_FLAGS if (case_id, leaf) in labels}
    if "MET" in statuses:
        return "present"
    return "doubtful" if "NEEDS_JUDGMENT" in statuses else "absent"


def subgroups(case, labels) -> dict[str, str]:
    age, sex = age_sex(case)
    return {
        "age band": age_band(age),
        "sex": sex,
        "red flag (gold)": red_flag(labels, case.case_id),
    }


def location(case, document_id: str) -> str:
    """Where a quote sits: the rendered record, the MRI order, or a note of its kind."""
    doc = next(d for d in case.documents if d.document_id == document_id)
    if doc.kind == "fhir_resource":
        return "rendered record"
    return "MRI order" if doc.source == "imaging_order" else f"note ({doc.source})"


def near_miss_difficulty(planted) -> dict[str, str]:
    """A planted near-miss's injection, and its template's concept and family (the catalog)."""
    t = templates.BY_ID[planted.template_id]
    return {"injection": planted.injection, "template family": f"{t.concept} {t.family}"}


def span_matches(span, planted: Sequence, text: str) -> list:
    """The planted spans a gold span matches (`metrics._recovered`, either way round)."""
    return [p for p in planted
            if p.span.document_id == span.document_id
            and (metrics._recovered(span, [p.span], text)
                 or metrics._recovered(p.span, [span], text))]  # fmt: skip


def span_difficulty(span, planted: Sequence, text: str) -> str:
    """The injection of the planted span a gold span matches, or `unplanted`."""
    hits = {p.injection for p in span_matches(span, planted, text)}
    if len(hits) > 1:
        raise ValueError(f"a gold span matches planted spans of {sorted(hits)}")
    return hits.pop() if hits else UNPLANTED


def near_miss_kind(span, stance: str, planted: Sequence, text: str) -> str:
    """What a gold span on a near-miss template is: its stance, and the planted span's role,
    template concept and family."""
    p = next(x for x in span_matches(span, planted, text) if x.injection == "NEAR_MISS")
    t = templates.BY_ID[p.template_id]
    return f"{stance}, planted {p.role}, {t.concept} {t.family}"


def table(items: Sequence[dict], factor: str, rows: Sequence[str],
          outcome: Callable[[dict, str], bool]) -> dict:  # fmt: skip
    """One factor's groups: pairs, cases, `small`, and per row the Wilson interval of `outcome`.

    Each item holds `case_id`, the factor's value, and what `outcome(item, row)` reads.
    """
    groups: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        groups[it[factor]].append(it)
    out = {}
    for g, members in sorted(groups.items()):
        n = len(members)
        out[g] = {"pairs": n, "cases": len({m["case_id"] for m in members}), "small": n < SMALL,
                  "rows": {r: asdict(wilson(sum(outcome(m, r) for m in members), n))
                           for r in rows}}  # fmt: skip
    return out
