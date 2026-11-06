"""Inter-annotator agreement: pairwise Cohen's kappa per criterion, the status disagreements
to settle, and the span differences to reconcile (B7.2; docs/specs/labels-agreement.md).

    uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl \
        --unblinded <handle>   # D-033: Track C's labeler saw the validation manifests
        [--plan <round plan.json> --part relabel|fresh]   # one part of a relabel round

It reads people's labels only (silver annotators are skipped) and never changes one.
"""

import argparse
import itertools
import json
from collections import defaultdict
from collections.abc import Collection, Sequence
from pathlib import Path

from policylens import config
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


def kappa_report(labels: Sequence[GoldLabel], tree: CriteriaTree | None = None,
                 unblinded: Collection[str] = (),
                 only: Collection[str] | None = None) -> dict:  # fmt: skip
    """Per criterion (or per criterion in `only`), each pair's kappa. A pair with an
    `unblinded` annotator (D-033) is marked, and `blind_mean_kappa` leaves it out. An
    adjudicated label is the settle's, not an independent labeler's, so it is left out."""
    by_unit = units([x for x in labels if not x.adjudicated])
    crits = sorted({c for _, c in by_unit} | ({n.id for n in tree.leaves()} if tree else set()))
    if only is not None:
        crits = [c for c in crits if c in only]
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
            seen = sorted({a, b} & set(unblinded))
            pairs.append({"pair": [a, b], "n": len(shared), "p_o": round(p_o, 4),
                          "kappa": None if k is None else round(k, 4),
                          **({"why_null": "both used one status throughout"} if k is None
                             else {}), **({"unblinded": seen} if seen else {})})  # fmt: skip
        mean = _mean([p["kappa"] for p in pairs])
        blind = _mean([p["kappa"] for p in pairs if "unblinded" not in p])
        out[crit] = {
            "units": len(mine),
            "pairs": pairs,
            "mean_kappa": mean,
            "below_threshold": mean is not None and mean < THRESHOLD,
            "no_shared_units": not pairs,
            **({"blind_mean_kappa": blind,
                "blind_below_threshold": blind is not None and blind < THRESHOLD}
               if unblinded else {}),
        }  # fmt: skip
    return out


def _mean(ks: Sequence[float | None]) -> float | None:
    vals = [k for k in ks if k is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def _evidence(x: GoldLabel) -> set[tuple]:
    return {(e.span.document_id, e.span.start_char, e.span.end_char, e.stance, e.support)
            for e in x.evidence}  # fmt: skip


def to_settle(labels: Sequence[GoldLabel], unblinded: Collection[str] = ()) -> dict:
    """Status disagreements, and span differences where statuses agree (adjudicated units are
    settled already). For a span difference, `used` is whose spans derive.py takes: the first
    blind handle, or an unblinded one only when no blind annotator labeled the unit (derive.py,
    C7.2; D-033). An entry involving an `unblinded` annotator names them."""
    disagree, spans = [], []
    for (case, crit), v in sorted(units(labels).items()):
        if len(v) < 2 or any(x.adjudicated for x in v.values()):
            continue
        statuses = {a: x.status for a, x in sorted(v.items())}
        who = sorted(set(v) & set(unblinded))
        seen = {"unblinded": who} if who else {}
        if len(set(statuses.values())) > 1:
            disagree.append({"case_id": case, "criterion_id": crit, "statuses": statuses,
                             **seen})  # fmt: skip
            continue
        ev = {a: _evidence(x) for a, x in v.items()}
        if len({frozenset(s) for s in ev.values()}) > 1:
            common = set.intersection(*ev.values())
            used = min(
                v.values(), key=lambda x: (x.annotator in unblinded, x.annotator, x.labeled_on)
            ).annotator  # as derive.py
            spans.append({
                "case_id": case, "criterion_id": crit, "status": next(iter(statuses.values())),
                "used": used, **seen,
                **({"used_unblinded": True} if used in unblinded else {}),
                "only": {a: sorted(list(t) for t in s - common) for a, s in sorted(ev.items())
                         if s - common},
            })  # fmt: skip
    return {"status_disagreements": disagree, "span_differences": spans}


def read_labels(path: Path) -> list[GoldLabel]:
    """Dev labels only: a holdout file is refused by its name, by being one of config's guarded
    paths, or by sitting in the guarded case directory (D-008)."""
    p = path.resolve()
    guarded = {config.GOLD_HOLDOUT.resolve(), config.SILVER_HOLDOUT.resolve()}
    if ("holdout" in p.name.lower() or p in guarded
            or config.CASES_HOLDOUT_DIR.resolve() in p.parents):  # fmt: skip
        raise SystemExit("holdout labels are never read from here (D-008)")
    return [GoldLabel.model_validate_json(x)
            for x in path.read_text(encoding="utf-8").splitlines() if x]  # fmt: skip


def plan_part(labels: Sequence[GoldLabel], plan: dict, part: str) -> tuple[list, list | None]:
    """(labels, leaves) of one part of a relabel round's plan: its cases, on the round's leaves
    only, so other leaves' round-1 labels on the same cases don't count; or on every leaf
    (leaves None) when the part's cases are all labeled in full (round 2b's fresh cases)."""
    if part not in ("relabel", "fresh") or not isinstance(plan.get(part), list):
        raise SystemExit(f"--part {part!r}: use one of the round plan's parts, relabel or fresh")
    if not plan[part]:
        raise SystemExit(f"--part {part}: round {plan.get('round')} has no {part} cases")
    keep = set(plan[part])
    leaves = None if keep <= set(plan.get("full", ())) else plan.get("leaves")
    return ([x for x in labels if x.case_id in keep
             and (leaves is None or x.criterion_id in leaves)], leaves)  # fmt: skip


def summary(report: dict) -> str:
    unblinded = report.get("unblinded", [])
    extra = " blind mean kappa |" if unblinded else ""
    lines = [f"| criterion | units | pairs (n, kappa) | mean kappa |{extra} |",
             "|---|---|---|---|" + ("---|" if unblinded else "") + "---|"]  # fmt: skip
    for crit, r in report["kappa"].items():
        pairs = "; ".join(f"{'/'.join(p['pair'])}{'*' if 'unblinded' in p else ''} "
                          f"({p['n']}, {p['kappa']})" for p in r["pairs"])  # fmt: skip
        low = r["below_threshold"] or r.get("blind_below_threshold", False)
        flag = ("REWRITE RUBRIC" if low
                else "no shared units" if r["no_shared_units"] else "")  # fmt: skip
        b = f" {r.get('blind_mean_kappa')} |" if unblinded else ""
        lines.append(f"| {crit} | {r['units']} | {pairs or '-'} | {r['mean_kappa']} |{b} {flag} |")
    s = report["settle"]
    lines.append(f"\n{len(s['status_disagreements'])} status disagreements, "
                 f"{len(s['span_differences'])} span differences to reconcile.")  # fmt: skip
    if unblinded:
        lines.append(f"* a pair with {', '.join(unblinded)}, who saw the validation manifests "
                     "(D-033). Their labels on validation cases are flagged.")  # fmt: skip
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--tree", type=Path)
    ap.add_argument("--out", type=Path, help="write the full report as JSON")
    ap.add_argument(
        "--unblinded",
        action="append",
        default=[],
        metavar="HANDLE",
        help="an annotator who saw the validation manifests (D-033); repeatable",
    )
    ap.add_argument("--plan", type=Path, help="a relabel round's plan, with --part")
    ap.add_argument("--part", help="relabel or fresh: score that part's cases on its leaves")
    a = ap.parse_args()
    if bool(a.plan) != bool(a.part):
        raise SystemExit("--plan and --part go together")
    labels, only = read_labels(a.labels), None
    if a.plan:
        labels, only = plan_part(labels, json.loads(a.plan.read_text(encoding="utf-8")), a.part)
    tree = (CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
            if a.tree else None)  # fmt: skip
    report = {"threshold": THRESHOLD, "kappa": kappa_report(labels, tree, a.unblinded, only),
              "settle": to_settle(labels, a.unblinded),
              **({"unblinded": sorted(a.unblinded), "unblinded_why": "D-033"}
                 if a.unblinded else {}),
              **({"plan": a.plan.name, "part": a.part} if a.plan else {})}  # fmt: skip
    print(summary(report))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                         newline="\n")  # fmt: skip


if __name__ == "__main__":
    main()
