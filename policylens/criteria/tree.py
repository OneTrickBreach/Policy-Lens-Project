"""Build criteria tree v0 from the steward's list (A6.2, D-030, docs/specs/criteria.md).

Every clause is placed in the policy text by exact match, and must occur there exactly once:
an ambiguous quote is never placed by guesswork. Each node's `text` is its span's quote, and
stage 1 (`check_tree`) runs on the result before anything is written.

    uv run python -m policylens.criteria.tree           # write the tree and its red flags
    uv run python -m policylens.criteria.tree --check   # fail unless a rebuild matches them
"""

import argparse
import json
import sys
from pathlib import Path

from policylens.config import CRITERIA_DIR
from policylens.ingest import lcd, parse
from policylens.schemas import CriteriaTree, Criterion, CriterionType, Document, SourceSpan
from policylens.verify.span import check_tree

VERSION = "v0"


def paths(version: str) -> tuple[Path, Path, Path]:
    """The source, tree and red-flag files of one tree version."""
    return (CRITERIA_DIR / f"tree_source.{version}.json",
            CRITERIA_DIR / f"criteria_tree.{version}.json",
            CRITERIA_DIR / f"red_flags.{version}.json")  # fmt: skip


SOURCE_PATH, TREE_PATH, RED_FLAGS_PATH = paths(VERSION)


def place(clause: str | dict, policy: Document) -> SourceSpan:
    """The span of `clause` in the policy: a quote that occurs exactly once, or a run of whole
    consecutive lines, from the line `from` through the line `through`. A quote that spans
    lines must also be whole lines. The LLM draft is placed by the same rules."""
    text = policy.text
    if isinstance(clause, str):
        start, end = _once(clause, text)
        if "\n" in clause:
            _whole_lines(text, start, end, clause)
        return policy.span(start, end)
    if set(clause) != {"from", "through"}:
        raise ValueError(f"a clause is a quote or {{'from', 'through'}}, not {clause!r}")
    start, _ = _once(clause["from"], text)
    _, end = _once(clause["through"], text)
    if end <= start:
        raise ValueError(f"{clause['through']!r} comes before {clause['from']!r}")
    _whole_lines(text, start, end, clause)
    return policy.span(start, end)


def _whole_lines(text: str, start: int, end: int, clause) -> None:
    if not (start == 0 or text[start - 1] == "\n") or not (end == len(text) or text[end] == "\n"):
        raise ValueError(f"the run {clause!r} must start and end on whole lines")
    if "\n\n" in text[start:end]:
        raise ValueError(f"the run {clause!r} crosses a paragraph break")


def _once(quote: str, text: str) -> tuple[int, int]:
    if not quote:
        raise ValueError("an empty clause")
    n = text.count(quote)
    if n != 1:
        raise ValueError(f"{quote[:60]!r} occurs {n} times in the policy, not exactly once")
    start = text.index(quote)
    return start, start + len(quote)


def _node(src: dict, policy: Document, red_flags: list[str]) -> Criterion:
    span = place(src["clause"], policy)
    leaf = src["operator"] == "LEAF"
    if leaf and src.get("red_flag"):
        red_flags.append(src["id"])
    if src.get("red_flag") and not leaf:
        raise ValueError(f"{src['id']}: only a leaf can be a red flag")
    return Criterion(
        id=src["id"],
        text=span.quote,
        policy_source=span,
        operator=src["operator"],
        type=CriterionType(src["type"]) if leaf else None,
        claim=src["claim"] if leaf else None,
        children=[_node(c, policy, red_flags) for c in src.get("children", [])],
    )


def build(source: dict, policy: Document, manifest) -> tuple[CriteriaTree, dict]:
    """The tree and its red-flag file, from the steward's list. Raises on any problem."""
    red_flags: list[str] = []
    tree = CriteriaTree(
        tree_version=source["tree_version"],
        policy_id=manifest.id,
        policy_version=manifest.version,
        retrieved_on=manifest.retrieved_on,
        policy_document_id=policy.document_id,
        root=_node(source["root"], policy, red_flags),
        signoffs=[],
    )
    if rejected := check_tree(tree, policy):
        raise ValueError(f"stage 1 rejected these nodes: {rejected}")
    return tree, {"tree_version": tree.tree_version, "red_flags": red_flags}


def dumps(tree: CriteriaTree, red_flags: dict) -> tuple[str, str]:
    return tree.model_dump_json(indent=1) + "\n", json.dumps(red_flags, indent=1) + "\n"


def load_tree(path: Path = TREE_PATH) -> CriteriaTree:
    return CriteriaTree.model_validate_json(path.read_text(encoding="utf-8"))


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fail unless a rebuild matches")
    args = p.parse_args(argv)
    source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    tree, red_flags = build(source, parse.load_policy(), lcd.load_manifest())
    texts = dumps(tree, red_flags)
    if args.check:
        stale = [p for p, t in zip((TREE_PATH, RED_FLAGS_PATH), texts, strict=True)
                 if not p.exists() or p.read_text(encoding="utf-8") != t]  # fmt: skip
        print("STALE: " + ", ".join(map(str, stale)) if stale else "OK: the committed tree matches")
        return 1 if stale else 0
    for path, text in zip((TREE_PATH, RED_FLAGS_PATH), texts, strict=True):
        path.write_text(text, encoding="utf-8", newline="\n")
    leaves = tree.leaves()
    print(f"{tree.tree_version}: {len(tree.nodes())} nodes, {len(leaves)} leaves, "
          f"red flags {red_flags['red_flags']}; stage 1 passed every node")  # fmt: skip
    print(f"Wrote {TREE_PATH} and {RED_FLAGS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
