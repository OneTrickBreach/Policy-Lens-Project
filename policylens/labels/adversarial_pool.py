"""The scored adversarial pool (B10.1; docs/specs/adversarial-subset.md, "The scored pool").

The plan's rule, fixed before labeling: a copy whose gold-derived outcome isn't its
transform's expected outcome is dropped from the scored pool and counted, never fixed. Its
labels stay in data/gold/adversarial_dev.jsonl. Expected is a records request missing exactly
the removed leaf (T1, T2, T3), and AUTO_APPROVE for an over-ask copy.

    uv run python -m policylens.labels.adversarial_pool          # check the committed list
    uv run python -m policylens.labels.adversarial_pool --write  # rewrite it from the labels

The list is data/gold/adversarial_dropped.json. A run on the adversarial pool leaves its
copies out (`dropped()`). The command prints IDs and counts only.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from policylens import config
from policylens.schemas import CriteriaTree, GoldLabel

DROPPED_PATH = config.GOLD_DIR / "adversarial_dropped.json"
RULE = ("a copy whose gold-derived outcome isn't its transform's expected outcome is dropped "
        "from the scored pool and counted, not fixed; its labels stay")  # fmt: skip
DECIDED = "2026-11-21"
# Why a copy is off, from its statuses and its source's gold (most specific first)
SOURCE = "source-gold-doesnt-approve"  # the source's own settled gold doesn't auto-approve
DOUBT = "doubtful-red-flag"  # a red flag in doubt sends the case to a nurse (D-021)
EXTRA = "more-than-the-removed-leaf"  # a records request for another leaf as well
OTHER = "other"


def expected(transform: str) -> tuple[str, list[str]]:
    from policylens.labels.prefill import REMOVED

    removed = sorted(REMOVED[transform])
    return ("INSUFFICIENT_DOCUMENTATION", removed) if removed else ("AUTO_APPROVE", [])


def drop_list(tree: CriteriaTree, copy_labels: Sequence[GoldLabel],
              dev_labels: Sequence[GoldLabel], side: Sequence[Mapping],
              red_flags: Collection[str]) -> list[dict]:  # fmt: skip
    """Every copy off its expected outcome, with its outcome, missing leaves and reason."""
    from policylens.decide import status_outcome
    from policylens.eval.derive import gold_statuses

    copies = gold_statuses(tree, copy_labels)
    sources = gold_statuses(tree, dev_labels)
    if missing := sorted({r["case_id"] for r in side} - copies.keys()):
        raise ValueError(f"copies with no gold labels: {missing[:3]}")
    out = []
    for r in sorted(side, key=lambda r: r["case_id"]):
        st = copies[r["case_id"]]
        outcome, miss = status_outcome(tree, st, red_flags=red_flags)
        want = expected(r["transform"])
        if (outcome, sorted(miss)) == want:
            continue
        src = sources.get(r["derived_from"])
        if src is not None and status_outcome(tree, src, red_flags=red_flags)[0] != "AUTO_APPROVE":
            reason = SOURCE
        elif outcome == "ESCALATE" and any(st.get(f) == "NEEDS_JUDGMENT" for f in red_flags):
            reason = DOUBT
        elif outcome == "INSUFFICIENT_DOCUMENTATION" and set(want[1]) < set(miss):
            reason = EXTRA
        else:
            reason = OTHER
        out.append({"case_id": r["case_id"], "transform": r["transform"],
                    "source": r["derived_from"], "source_pool": r["source_pool"],
                    "outcome": outcome, "missing": sorted(miss), "expected": want[0],
                    "expected_missing": want[1], "reason": reason})  # fmt: skip
    return out


def record(rows: Sequence[dict], side: Sequence[Mapping]) -> dict:
    """The committed list, with the pool that stays, per transform."""
    dropped = {x["case_id"] for x in rows}
    kept = Counter(r["transform"] for r in side if r["case_id"] not in dropped)
    return {
        "rule": RULE,
        "decided": DECIDED,
        "copies": list(rows),
        "scored": {"total": sum(kept.values()), "by_transform": dict(sorted(kept.items()))},
        "dropped": {
            "total": len(rows),
            "by_reason": dict(sorted(Counter(x["reason"] for x in rows).items())),
        },
    }


def dropped(path: Path = DROPPED_PATH) -> set[str]:
    """The copy IDs left out of the scored adversarial pool (empty if no list is committed)."""
    if not path.exists():
        return set()
    return {x["case_id"] for x in json.loads(path.read_text(encoding="utf-8"))["copies"]}


def _inputs():
    from policylens.labels import sheets
    from policylens.labels.agreement import read_labels

    tree = CriteriaTree.model_validate_json(
        (config.CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    side = [json.loads(x) for x in (config.MANIFESTS_DIR / "pt_missing_sources.jsonl")
            .read_text(encoding="utf-8").splitlines() if x]  # fmt: skip
    return (
        tree,
        read_labels(config.GOLD_DIR / "adversarial_dev.jsonl"),
        read_labels(config.GOLD_DEV),
        side,
        sheets.red_flags_for(tree),
    )


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="rewrite the committed list")
    a = ap.parse_args(argv)
    tree, copy_labels, dev_labels, side, flags = _inputs()
    rec = record(drop_list(tree, copy_labels, dev_labels, side, flags), side)
    text = json.dumps(rec, indent=2) + "\n"
    if a.write:
        DROPPED_PATH.write_text(text, encoding="utf-8", newline="\n")
    elif not DROPPED_PATH.exists() or DROPPED_PATH.read_text(encoding="utf-8") != text:
        print(f"{DROPPED_PATH.name} differs from what the labels give: rewrite it with --write",
              file=sys.stderr)  # fmt: skip
        return 1
    print(f"scored: {rec['scored']['total']} {rec['scored']['by_transform']}; dropped: "
          f"{rec['dropped']['total']} {rec['dropped']['by_reason']}")  # fmt: skip
    for x in rec["copies"]:
        print(f"  {x['case_id']} {x['transform']} (source {x['source']}): {x['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
