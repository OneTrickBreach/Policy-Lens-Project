"""Card F1's baseline: a rule-based transcription of the policy into a criteria tree (F1/rules,
Track C's row).

As card F1 (field 3) describes it, and as an analyst turns an LCD into a checklist by hand:
- **One leaf per policy sentence that states a coverage condition:** a sentence with a
  condition cue ("must", "is required", "may be allowed", "providing", ...) and no billing,
  coding or enrollment cue.
- **Typed by an ordered cue list:** judgment words first ("reasonable", "considered", "will
  affect", ...) mean JUDGMENT; then durations and dates mean TEMPORAL; anything else is
  OBJECTIVE. It never writes UNRESOLVABLE.
- **The claim quotes the clause into a fixed template,** so it can't narrow or broaden it.
- **An OR wherever the policy lists alternatives:** a lead-in line ending in a colon, over the
  lines it introduces; and a sentence opening "However," over the rule it qualifies.

The cue lists are data (`policylens/criteria/rules/f1_rules.json`), written from the
criterion taxonomy's definitions and the validation section only. Its trials run on the
validation section, the Associated Information section Track A's drafter uses too
(criteria/extract.py). The full policy is drafted once, after the rules are frozen
(`--full`), as card F1 asks of every candidate.

    uv run python -m policylens.criteria.rules_draft             # a validation trial
    uv run python -m policylens.criteria.rules_draft --full      # once, after the freeze
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from policylens.config import CACHE_DIR, CRITERIA_DIR
from policylens.schemas import CriteriaTree, Criterion, CriterionType, Document
from policylens.verify.span import check_tree

RULES_PATH = Path(__file__).parent / "rules" / "f1_rules.json"
VALIDATION_SECTION = "lblAssociatedInformation"  # the same validation text as Track A's row
LIVE_PAGE = CACHE_DIR / "policy" / "L34220-v40.live.html"
DRAFTS_DIR = CRITERIA_DIR / "drafts"
RISKY = {CriterionType.JUDGMENT.value, CriterionType.UNRESOLVABLE.value}


@dataclass
class Leaf:
    id: str
    start: int
    end: int
    type: str
    claim: str
    group: int | None = None  # leaves sharing a group are alternatives (an OR)


@dataclass
class RulesDraft:
    rules_version: str
    text_span: tuple[int, int]
    leaves: list[Leaf] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    tree: CriteriaTree | None = None


def load_rules(path: Path = RULES_PATH) -> dict:
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("condition", "exclude", "judgment", "temporal"):
        rules[f"_{key}"] = [re.compile(p) for p in rules[key]]
    for key in ("sentence_split", "alternative", "list_lead", "continues"):
        rules[f"_{key}"] = re.compile(rules[key])
    return rules


def _lines(text: str, lo: int, hi: int) -> list[tuple[int, int]]:
    """(start, end) of each non-empty line in text[lo:hi]."""
    out, start = [], lo
    for part in text[lo:hi].split("\n"):
        end = start + len(part)
        if part.strip():
            s = start + len(part) - len(part.lstrip())
            out.append((s, start + len(part.rstrip())))
        start = end + 1
    return out


def sentences(text: str, start: int, end: int, split: re.Pattern) -> list[tuple[int, int]]:
    """(start, end) of each sentence in one line, trimmed."""
    out, prev = [], start
    for m in split.finditer(text, start, end):
        out.append((prev, m.start()))
        prev = m.end()
    out.append((prev, end))
    return [(s, e) for s, e in out if text[s:e].strip()]


def _type(clause: str, rules: dict) -> str:
    if any(p.search(clause) for p in rules["_judgment"]):
        return CriterionType.JUDGMENT.value
    if any(p.search(clause) for p in rules["_temporal"]):
        return CriterionType.TEMPORAL.value
    return CriterionType.OBJECTIVE.value


def _continues(text: str, prev: Leaf, start: int, noun: str) -> bool:
    """A sentence opening "The <noun>" continues the condition just before it, in the same
    line, when that condition names the noun: one requirement told in two sentences."""
    between = text[prev.end : start]
    return "\n" not in between and re.search(rf"\b{re.escape(noun)}\b", text[prev.start : prev.end],
                                              re.IGNORECASE) is not None  # fmt: skip


def transcribe(text: str, lo: int, hi: int, rules: dict) -> list[Leaf]:
    """The leaves of text[lo:hi], in order, with their OR groups."""
    leaves: list[Leaf] = []
    group, items_of = 0, None  # items_of: the open list's group, while its items run

    def add(s: int, e: int, g: int | None) -> None:
        clause = text[s:e]
        n = len(leaves) + 1
        claim = rules["claim_template"].format(clause=clause)
        leaves.append(Leaf(id=f"C{n}.rule_{n}", start=s, end=e, type=_type(clause, rules),
                           claim=claim, group=g))  # fmt: skip

    lines = _lines(text, lo, hi)
    for i, (ls, le) in enumerate(lines):
        line = text[ls:le]
        blank_before = i > 0 and "\n\n" in text[lines[i - 1][1] : ls]
        if items_of is not None and (blank_before or rules["_list_lead"].search(line)):
            items_of = None  # a paragraph break or a new lead-in ends the list
        if rules["_list_lead"].search(line):
            group += 1
            items_of = group
            continue
        if items_of is not None:  # a listed alternative: no condition cue needed
            if not any(p.search(line) for p in rules["_exclude"]):
                add(ls, le, items_of)
            continue
        for s, e in sentences(text, ls, le, rules["_sentence_split"]):
            clause = text[s:e]
            if not any(p.search(clause) for p in rules["_condition"]):
                continue
            if any(p.search(clause) for p in rules["_exclude"]):
                continue
            if (
                (m := rules["_continues"].match(clause))
                and leaves
                and _continues(text, leaves[-1], s, m.group(1))
            ):
                leaves[-1].end = e  # "The order must ..." after "... order is required ..."
                leaves[-1].type = _type(text[leaves[-1].start : e], rules)
                leaves[-1].claim = rules["claim_template"].format(clause=text[leaves[-1].start : e])
                continue
            if (m := rules["_alternative"].match(clause)) and leaves:
                prev = leaves[-1]
                if prev.group is None:
                    group += 1
                    prev.group = group
                add(s + m.end(), e, prev.group)  # the exception, without its "However,"
                continue
            add(s, e, None)
    # A group of one is no alternative.
    sizes = {g: sum(leaf.group == g for leaf in leaves) for g in {leaf.group for leaf in leaves}}
    for leaf in leaves:
        if leaf.group is not None and sizes[leaf.group] < 2:
            leaf.group = None
    return leaves


def build_tree(policy: Document, leaves: list[Leaf], lo: int, hi: int, manifest) -> CriteriaTree:
    """Root AND over the leaves, each OR group as one child. Node spans are verbatim runs."""

    def leaf_node(leaf: Leaf) -> Criterion:
        return Criterion(id=leaf.id, text=policy.text[leaf.start:leaf.end],
                         policy_source=policy.span(leaf.start, leaf.end), operator="LEAF",
                         type=CriterionType(leaf.type), claim=leaf.claim)  # fmt: skip

    children, done = [], set()
    for leaf in leaves:
        if leaf.group is None:
            children.append(leaf_node(leaf))
        elif leaf.group not in done:
            done.add(leaf.group)
            mine = [x for x in leaves if x.group == leaf.group]
            s, e = mine[0].start, mine[-1].end
            children.append(Criterion(id=f"C{len(leaves) + leaf.group}.alternatives_{leaf.group}",
                                      text=policy.text[s:e], policy_source=policy.span(s, e),
                                      operator="OR", type=None, claim=None,
                                      children=[leaf_node(x) for x in mine]))  # fmt: skip
    first = _lines(policy.text, lo, hi)[0]
    root = Criterion(id="C0.root", text=policy.text[first[0] : first[1]],
                     policy_source=policy.span(*first), operator="AND", type=None, claim=None,
                     children=children)  # fmt: skip
    return CriteriaTree(tree_version="v0", policy_id=manifest.id, policy_version=manifest.version,
                        retrieved_on=manifest.retrieved_on, policy_document_id=policy.document_id,
                        root=root, signoffs=[])  # fmt: skip


def draft(policy: Document, lo: int, hi: int, manifest, rules: dict) -> RulesDraft:
    d = RulesDraft(rules["version"], (lo, hi), transcribe(policy.text, lo, hi, rules))
    try:
        d.tree = build_tree(policy, d.leaves, lo, hi, manifest)
    except ValueError as e:
        d.problems.append(f"tree: {e}")
        return d
    if rejected := check_tree(d.tree, policy):
        d.problems.append(f"stage 1 rejected: {rejected}")
        d.tree = None
    return d


def overlap(leaf: Leaf, ref: Criterion) -> float:
    """Card F1's clause match: shared characters over the two clauses' union."""
    s, e = ref.policy_source.start_char, ref.policy_source.end_char
    shared = max(0, min(leaf.end, e) - max(leaf.start, s))
    union = (leaf.end - leaf.start) + (e - s) - shared
    return shared / union if union else 0.0


def evaluate(leaves: list[Leaf], reference: list[Criterion]) -> dict:
    """The automatic part of card F1's faithful-leaf rate on these reference leaves: a draft
    leaf with an overlapping clause (at least 0.5) and the same type. Claim scope is judged
    by people (field 5), so it isn't scored here. Also: dangerous typing (a JUDGMENT or
    UNRESOLVABLE reference leaf overlapped by an automatable draft leaf at all) and spurious
    draft leaves (overlapping no reference leaf by 0.5)."""
    rows, used = [], set()
    for ref in reference:
        best = max(leaves, key=lambda leaf, ref=ref: overlap(leaf, ref), default=None)
        o = overlap(best, ref) if best else 0.0
        matched = best is not None and o >= 0.5
        if matched:
            used.add(best.id)
        rows.append({"reference": ref.id, "reference_type": ref.type.value,
                     "draft": best.id if matched else None, "overlap": round(o, 3),
                     "draft_type": best.type if matched else None,
                     "clause_and_type": matched and best.type == ref.type.value})  # fmt: skip
    risky = [ref for ref in reference if ref.type.value in RISKY]
    dangerous = sorted({(ref.id, leaf.id) for ref in risky for leaf in leaves
                        if leaf.type not in RISKY and overlap(leaf, ref) > 0})  # fmt: skip
    return {
        "reference_leaves": len(reference),
        "clause_matched": sum(r["draft"] is not None for r in rows),
        "clause_and_type": sum(r["clause_and_type"] for r in rows),
        "dangerous_typing": [list(x) for x in dangerous],
        "spurious": [leaf.id for leaf in leaves if leaf.id not in used],
        "rows": rows,
    }


def policy_document():
    """The pinned policy's Document and line map: the pinned page if it is here, else the
    local live copy, accepted only if its policy text is the frozen tree's (D-038)."""
    from policylens.ingest import lcd, parse

    try:
        return parse.parse_page(parse.pinned_page())
    except (FileNotFoundError, ValueError):
        page = LIVE_PAGE.read_bytes()
    doc, lines = parse.parse_page(page)
    frozen = json.loads((CRITERIA_DIR / "frozen.json").read_text(encoding="utf-8"))
    if doc.document_id != frozen["v1"]["policy_document_id"]:
        raise ValueError(f"{LIVE_PAGE.name} carries {doc.document_id}, not the frozen policy")
    lcd.check_page(page)
    return doc, lines


def main(argv: list[str]) -> int:
    from policylens.criteria.tree import load_tree
    from policylens.ingest import lcd

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--full", action="store_true", help="the whole policy, once, after freezing")
    args = p.parse_args(argv)
    rules = load_rules()
    doc, lines = policy_document()
    manifest = lcd.load_manifest()
    reference = [leaf for leaf in load_tree(CRITERIA_DIR / "criteria_tree.v1.json").leaves()]
    if args.full:
        lo, hi = 0, len(doc.text)
    else:
        kept = [ln for ln in lines if ln.source["section"] == VALIDATION_SECTION]
        lo, hi = min(ln.start for ln in kept), max(ln.end for ln in kept)
        reference = [r for r in reference if lo <= r.policy_source.start_char
                     and r.policy_source.end_char <= hi]  # fmt: skip
    d = draft(doc, lo, hi, manifest, rules)
    result = {"rules_version": d.rules_version, "text": "full" if args.full else "validation",
              "leaves": [asdict(leaf) for leaf in d.leaves], "problems": d.problems,
              "tree": d.tree.model_dump(mode="json") if d.tree else None}  # fmt: skip
    if args.full:
        out = DRAFTS_DIR / f"rules.{d.rules_version}.json"
    else:
        result["validation"] = evaluate(d.leaves, reference)
        out = CACHE_DIR / "criteria" / f"rules.validation.{d.rules_version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                   newline="\n")  # fmt: skip
    print(f"{len(d.leaves)} leaves, {'a valid tree' if d.tree else d.problems}; wrote {out}")
    if not args.full:
        v = result["validation"]
        print(f"validation: {v['clause_and_type']}/{v['reference_leaves']} clause and type, "
              f"{v['clause_matched']} clause only, dangerous {v['dangerous_typing']}, "
              f"spurious {v['spurious']}")  # fmt: skip
        for row in v["rows"]:
            print(f"  {row}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
