"""Inter-annotator agreement: pairwise Cohen's kappa per criterion, the status disagreements
to settle, and the span differences to reconcile (B7.2; docs/specs/labels-agreement.md).

    uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl

It reads people's labels only (silver annotators are skipped) and never changes one.
"""

import argparse
import itertools
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from policylens.schemas import CriteriaTree, GoldLabel

THRESHOLD = 0.70  # PLAN.md §9.5: below this, the criterion's rubric is rewritten
STATUSES = ("MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT")


def human(labels: Sequence[GoldLabel]) -> list[GoldLabel]:
    return [x for x in labels if not x.annotator.startswith("silver:")]


def units(labels: Sequence[GoldLabel]) -> dict[tuple[str, str], dict[str, GoldLabel]]:
    """(case, criterion) -> {annotator: label}, people only."""
    out: dict[tuple[str, str], dict[str, GoldLabel]] = defaultdict(dict)
    for x in human(labels):
        if x.annotator in out[(x.case_id, x.criterion_id)]:
            raise ValueError(f"{x.case_id} {x.criterion_id}: two labels by {x.annotator}")
        out[(x.case_id, x.criterion_id)][x.annotator] = x
    return dict(out)


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> tuple[float, float | None]:
    """(p_o, kappa) for two annotators' statuses on the same units; kappa is None when
    p_e = 1 (both used one and the same status throughout), never 1.0."""
    if len(a) != len(b) or not a:
        raise ValueError("kappa needs two equal, non-empty sequences")
    n = len(a)
    p_o = sum(x == y for x, y in zip(a, b, strict=True)) / n
    p_e = sum((a.count(s) / n) * (b.count(s) / n) for s in STATUSES)
    if abs(1 - p_e) < 1e-12:
        return p_o, None
    return p_o, (p_o - p_e) / (1 - p_e)


def kappa_report(labels: Sequence[GoldLabel], tree: CriteriaTree | None = None) -> dict:
    by_unit = units(labels)
    crits = sorted({c for _, c in by_unit} | ({n.id for n in tree.leaves()} if tree else set()))
    out = {}
    for crit in crits:
        mine = {case: v for (case, c), v in by_unit.items() if c == crit and len(v) >= 2}
        annotators = sorted({a for v in mine.values() for a in v})
        pairs = []
        for a, b in itertools.combinations(annotators, 2):
            shared = sorted(case for case, v in mine.items() if a in v and b in v)
            if not shared:
                continue
            p_o, k = cohen_kappa([mine[c][a].status for c in shared],
                                 [mine[c][b].status for c in shared])  # fmt: skip
            pairs.append({"pair": [a, b], "n": len(shared), "p_o": round(p_o, 4),
                          "kappa": None if k is None else round(k, 4),
                          **({"why_null": "both used one status throughout"} if k is None
                             else {})})  # fmt: skip
        ks = [p["kappa"] for p in pairs if p["kappa"] is not None]
        mean = round(sum(ks) / len(ks), 4) if ks else None
        out[crit] = {
            "units": len(mine),
            "pairs": pairs,
            "mean_kappa": mean,
            "below_threshold": mean is not None and mean < THRESHOLD,
            "no_shared_units": not pairs,
        }
    return out


def _evidence(x: GoldLabel) -> set[tuple]:
    return {(e.span.document_id, e.span.start_char, e.span.end_char, e.stance, e.support)
            for e in x.evidence}  # fmt: skip


def to_settle(labels: Sequence[GoldLabel]) -> dict:
    """Status disagreements, and span differences where statuses agree (adjudicated units are
    settled already). For a span difference, `used` is whose spans derive.py takes."""
    disagree, spans = [], []
    for (case, crit), v in sorted(units(labels).items()):
        if len(v) < 2 or any(x.adjudicated for x in v.values()):
            continue
        statuses = {a: x.status for a, x in sorted(v.items())}
        if len(set(statuses.values())) > 1:
            disagree.append({"case_id": case, "criterion_id": crit, "statuses": statuses})
            continue
        ev = {a: _evidence(x) for a, x in v.items()}
        if len({frozenset(s) for s in ev.values()}) > 1:
            common = set.intersection(*ev.values())
            used = min(v.values(), key=lambda x: (x.annotator, x.labeled_on)).annotator
            spans.append({
                "case_id": case, "criterion_id": crit, "status": next(iter(statuses.values())),
                "used": used,
                "only": {a: sorted(list(t) for t in s - common) for a, s in sorted(ev.items())
                         if s - common},
            })  # fmt: skip
    return {"status_disagreements": disagree, "span_differences": spans}


def read_labels(path: Path) -> list[GoldLabel]:
    if "holdout" in path.name.lower():
        raise SystemExit("holdout labels are never read from here (D-008)")
    return [GoldLabel.model_validate_json(x)
            for x in path.read_text(encoding="utf-8").splitlines() if x]  # fmt: skip


def summary(report: dict) -> str:
    lines = ["| criterion | units | pairs (n, kappa) | mean kappa | |", "|---|---|---|---|---|"]
    for crit, r in report["kappa"].items():
        pairs = "; ".join(f"{'/'.join(p['pair'])} ({p['n']}, {p['kappa']})" for p in r["pairs"])
        flag = ("REWRITE RUBRIC" if r["below_threshold"]
                else "no shared units" if r["no_shared_units"] else "")  # fmt: skip
        lines.append(f"| {crit} | {r['units']} | {pairs or '-'} | {r['mean_kappa']} | {flag} |")
    s = report["settle"]
    lines.append(f"\n{len(s['status_disagreements'])} status disagreements, "
                 f"{len(s['span_differences'])} span differences to reconcile.")  # fmt: skip
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--tree", type=Path)
    ap.add_argument("--out", type=Path, help="write the full report as JSON")
    a = ap.parse_args()
    labels = read_labels(a.labels)
    tree = (CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
            if a.tree else None)  # fmt: skip
    report = {"threshold": THRESHOLD, "kappa": kappa_report(labels, tree),
              "settle": to_settle(labels)}  # fmt: skip
    print(summary(report))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                         newline="\n")  # fmt: skip


if __name__ == "__main__":
    main()
