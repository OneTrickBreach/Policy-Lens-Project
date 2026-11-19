"""C9.3: stage 2 checked against gold support labels (D-009; PLAN.md §12, C9.3; §16 risks).

Every gold evidence span carries a person's support label: does this span do what its
stance says (ENTAILED), or not (NOT_ENTAILED)? Stage 2 is run on exactly those spans, as
the pipeline runs it (`verify/support.py`: the onset check, then the NLI model, with the
pipeline's context width), and its verdict is compared with the person's. Stage 2 accepts a
span when its verdict is ENTAILED; the gold label accepts it when its support is ENTAILED.

- **Disagreement:** spans where stage 2 and the person don't agree on accepting it.
- **False acceptance:** spans the person rejected that stage 2 accepted. This is the
  dangerous direction: stage 2's acceptance is what lets a case approve.
- **False rejection:** spans the person accepted that stage 2 rejected. This costs
  coverage: the case goes to a nurse.

The rule (C9.3, as the originator asked): if disagreement exceeds 10%, stage 2 becomes
advisory. It can still force an escalation, but its acceptance can't approve a case
(pipeline.py, `stage2="advisory"`). The headline counts spans on leaves stage 2 can gate:
a JUDGMENT or UNRESOLVABLE leaf always needs a person whatever stage 2 says, so its spans
are reported apart. Measured on gold validation only: dev-test isn't scored before the row
freeze (D-042).
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import asdict

from policylens.decide.aggregate import ALWAYS_ESCALATE
from policylens.eval.wilson import wilson
from policylens.schemas import CriteriaTree, Evidence, GoldLabel, PARequest
from policylens.verify.nli import NLIScorer
from policylens.verify.support import verify_support

ADVISORY_ABOVE = 0.10  # C9.3: more disagreement than this makes stage 2 advisory


def judged(
    tree: CriteriaTree,
    cases: Sequence[PARequest],
    labels: Sequence[GoldLabel],
    scorer: NLIScorer,
    *,
    neighbors: int = 0,
    template: str = "claim",
    mapping: str = "argmax",
) -> list[dict]:
    """Stage 2's verdict on every gold span, one row per (label, span). `template` and
    `mapping` are card F2's baseline options (`verify/support.py`); defaults are support-v1."""
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    by_case: dict[str, list[GoldLabel]] = defaultdict(list)
    for g in labels:
        by_case[g.case_id].append(g)
    rows = []
    for case in cases:
        items = [(g, e) for g in by_case.get(case.case_id, []) for e in g.evidence]
        evidence = [Evidence(criterion_id=g.criterion_id, span=e.span, stance=e.stance,
                             span_verified=True, support_verdict="UNCHECKED",
                             support_score=None, verifier=None)
                    for g, e in items]  # fmt: skip
        judged_evidence = verify_support(evidence, tree, case, scorer, neighbors=neighbors,
                                         template=template, mapping=mapping)  # fmt: skip
        for (g, e), v in zip(items, judged_evidence, strict=True):
            rows.append({
                "case_id": case.case_id, "criterion_id": g.criterion_id,
                "gates": leaves[g.criterion_id].type not in ALWAYS_ESCALATE,
                "document_id": e.span.document_id, "start_char": e.span.start_char,
                "end_char": e.span.end_char, "stance": e.stance, "gold": e.support,
                "verdict": v.support_verdict, "score": v.support_score,
                "verifier": v.verifier, "annotator": g.annotator,
            })  # fmt: skip
    return rows


def _agreement(rows: Sequence[dict]) -> dict:
    accepted = [r for r in rows if r["gold"] == "ENTAILED"]
    rejected = [r for r in rows if r["gold"] != "ENTAILED"]
    disagree = sum((r["verdict"] == "ENTAILED") != (r["gold"] == "ENTAILED") for r in rows)
    return {
        "spans": len(rows),
        "disagreement": asdict(wilson(disagree, len(rows))),
        "false_acceptance": asdict(
            wilson(sum(r["verdict"] == "ENTAILED" for r in rejected), len(rejected))
        ),  # fmt: skip
        "false_rejection": asdict(
            wilson(sum(r["verdict"] != "ENTAILED" for r in accepted), len(accepted))
        ),  # fmt: skip
    }


def summarize(rows: Sequence[dict], *, unblinded: Collection[str] = ()) -> dict:
    """The C9.3 measurement: the headline on gating leaves, its breakdowns, and the rule."""
    gating = [r for r in rows if r["gates"]]
    head = _agreement(gating)
    point, low, high = (head["disagreement"][k] for k in ("point", "low", "high"))

    def by(key: str, subset: Sequence[dict]) -> dict:
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in subset:
            groups[str(r[key])].append(r)
        return {k: _agreement(v) for k, v in sorted(groups.items())}

    return {
        "gating_leaves": head,
        "all_leaves": _agreement(rows),
        "confusion": {
            gold: dict(sorted(Counter(r["verdict"] for r in gating if r["gold"] == gold).items()))
            for gold in sorted({r["gold"] for r in gating})
        },  # fmt: skip
        "by_stance": by("stance", gating),
        "by_verifier": by("verifier", gating),
        "by_criterion": by("criterion_id", rows),
        "spans_from_unblinded": sum(r["annotator"] in unblinded for r in rows),
        "rule": {
            "advisory_above": ADVISORY_ABOVE,
            "advisory": point is not None and point > ADVISORY_ABOVE,
            # Settled by this sample when the whole interval is on one side of the line.
            "interval_clear_of_the_line": low > ADVISORY_ABOVE or high <= ADVISORY_ABOVE,
        },
    }
