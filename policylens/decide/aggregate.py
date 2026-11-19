"""The PLAN.md §5 decision rules, v1 (C10.1, D-054): leaf status, readings, tree walk,
outcome precedence, stage-2 mode and the records request.

One module holds every rule that turns verified evidence into an outcome, so D-054 maps onto
it line by line. The pipeline, B1 and the gold derivation call it; none of them decides on
its own. In order:

1. `leaf_status`: one leaf's status from its evidence (§5's leaf rules).
2. `reading_status`: the same, for one reading of the chart (a sample, or the samples'
   union), when the reading said something about the leaf that can't be used.
3. `combined_status`: the samples' readings combined (rule 3's sample disagreement on a red
   flag, and no MET on a single reading).
4. `outcome`, `status_outcome`: the tree walk and rules 1 to 4.
5. `case_outcome`: rule 1 under the stage-2 mode (D-047), and the leaves to ask records for.
6. `missing_items`: the records request itself (D-002), in Track A's words
   (`criteria/routing.py`, `data/criteria/requests.<version>.json`, A8.1).

Rule 5, the confidence threshold, is C10.2's (`decide/confidence.py`).

Rule 3 (D-021) needs to know which leaves are red flags, and the tree schema can't say so.
Every caller passes `red_flags` explicitly: the IDs of the red-flag leaves
(`data/criteria/red_flags.v1.json` for tree v1), or an empty set to state that the tree has
none. It is required, so nobody can forget it and quietly turn a doubtful red flag into a
records request.
"""

import hashlib
import json
from collections.abc import Collection, Mapping, Sequence

from policylens.schemas import (
    CriteriaTree,
    Criterion,
    CriterionResult,
    CriterionStatus,
    CriterionType,
    Evidence,
    MissingItem,
)
from policylens.schemas.results import Outcome

ALWAYS_ESCALATE = {CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE}
STAGE2_MODES = ("gate", "advisory")
MIN_MET_READINGS = 2  # no approval rests on a single reading of the chart (D-054)
# A citation stage 1 rejected, of this stance, would have changed this status (D-054).
LOST_MATTERS: dict[str, frozenset[str]] = {
    "NOT_DOCUMENTED": frozenset({"SUPPORTS", "REFUTES"}),
    "MET": frozenset({"REFUTES"}),
    "NOT_MET": frozenset({"SUPPORTS"}),
}


def leaf_status(leaf: Criterion, evidence: Sequence[Evidence]) -> CriterionStatus:
    """§5: qualifying SUPPORTS only → MET; qualifying REFUTES only → NOT_MET; both →
    NEEDS_JUDGMENT; neither → NOT_DOCUMENTED. JUDGMENT and UNRESOLVABLE leaves always
    need judgment, whatever their evidence.

    Spans that passed stage 1 but that stage 2 didn't accept, with nothing that qualifies,
    make the leaf NEEDS_JUDGMENT (D-054, settling the §5 / §7.3 question open since C5.4).
    §5's "no surviving evidence" means nothing survived stage 1: §7.3 says NOT_DOCUMENTED has
    no verified evidence, and the schema enforces it. The chart does say something (a
    near-miss, a contradicted span), so a nurse looks rather than the provider being asked
    for records (D-002).
    """
    if leaf.type in ALWAYS_ESCALATE:
        return "NEEDS_JUDGMENT"
    supports = any(e.qualifies and e.stance == "SUPPORTS" for e in evidence)
    refutes = any(e.qualifies and e.stance == "REFUTES" for e in evidence)
    if supports and refutes:
        return "NEEDS_JUDGMENT"
    if supports:
        return "MET"
    if refutes:
        return "NOT_MET"
    if any(e.span_verified for e in evidence):
        return "NEEDS_JUDGMENT"
    return "NOT_DOCUMENTED"


def reading_status(
    leaf: Criterion, evidence: Sequence[Evidence], *, unusable: bool, lost: Collection[str]
) -> CriterionStatus:
    """One reading's status of `leaf`: a sample's, or the union of the samples'.

    - `unusable`: the reading said something about this leaf that can't be attributed or
      parsed (B1's rule, baselines/b1_naive.py: a dropped item for the leaf, or an item naming
      no known criterion). What we couldn't read is never read as silence: NEEDS_JUDGMENT.
    - `lost`: the stances of this leaf's citations that stage 1 rejected (a paraphrase, a
      quote from nowhere). When one could have changed the status (`LOST_MATTERS`), the leaf
      is NEEDS_JUDGMENT: a doubtful red flag sent for records is what D-021 forbids, a
      paraphrased refutation read as silence is the collapse D-002 forbids, and a paraphrased
      refutation beside a real support must not approve.
    """
    if unusable:
        return "NEEDS_JUDGMENT"
    status = leaf_status(leaf, evidence)
    if set(lost) & LOST_MATTERS.get(status, frozenset()):
        return "NEEDS_JUDGMENT"
    return status


def combined_status(
    union: CriterionStatus | None, per_sample: Sequence[CriterionStatus], *, red_flag: bool
) -> CriterionStatus:
    """The leaf's status from the samples' union reading and each sample's own (C8.2).

    - No usable sample: nobody has read the chart, so NEEDS_JUDGMENT.
    - Rule 3's "the extraction samples disagree" (D-021): on a red-flag leaf, samples that
      disagree, at least one reading it MET or NEEDS_JUDGMENT, make it NEEDS_JUDGMENT.
      "Refuted" against "silent" isn't a doubtful red flag.
    - A leaf is MET only when at least MIN_MET_READINGS samples read it MET.
    """
    if not per_sample:
        return "NEEDS_JUDGMENT"
    if union is None:
        raise ValueError("a union reading is needed when samples were read")
    seen = set(per_sample)
    if red_flag and len(seen) > 1 and seen & {"MET", "NEEDS_JUDGMENT"}:
        return "NEEDS_JUDGMENT"
    if union == "MET" and list(per_sample).count("MET") < MIN_MET_READINGS:
        return "NEEDS_JUDGMENT"
    return union


def satisfied(node: Criterion, status: Mapping[str, CriterionStatus]) -> bool:
    """The node holds using MET leaves only: AND needs every child, OR any."""
    if node.operator == "LEAF":
        return status[node.id] == "MET"
    held = (satisfied(c, status) for c in node.children)
    return all(held) if node.operator == "AND" else any(held)


def missing_for_a_path(node: Criterion, status: Mapping[str, CriterionStatus]) -> list[str] | None:
    """The NOT_DOCUMENTED leaves whose records would complete a satisfying path, or None if
    every path is blocked by a NOT_MET or NEEDS_JUDGMENT leaf.

    Under an OR, a child that already holds needs nothing. Otherwise the request is for the
    first open child in the tree's order, not the one missing the fewest leaves: the tree puts
    the no-red-flag path (C14) before the red flags under C1, so a chart silent on both asks
    for conservative-care records, not for a red flag (Track A's decision 5, draft.md; D-054,
    Track A's review of Nov 17). A shortest-path rule asked only for C4's trauma records
    there, since one red flag is one leaf and the care path two."""
    if node.operator == "LEAF":
        s = status[node.id]
        return [] if s == "MET" else [node.id] if s == "NOT_DOCUMENTED" else None
    parts = [missing_for_a_path(c, status) for c in node.children]
    if node.operator == "AND":
        if any(p is None for p in parts):
            return None
        return [leaf for p in parts for leaf in p]
    if any(p == [] for p in parts):
        return []
    return next((p for p in parts if p is not None), None)


def check_red_flags(tree: CriteriaTree, red_flags: Collection[str]) -> frozenset[str]:
    leaves = {leaf.id for leaf in tree.leaves()}
    if unknown := set(red_flags) - leaves:
        raise ValueError(f"red flags that aren't leaves of the tree: {sorted(unknown)}")
    return frozenset(red_flags)


def outcome(
    tree: CriteriaTree, results: Sequence[CriterionResult], *, red_flags: Collection[str]
) -> tuple[Outcome, list[str]]:
    """(outcome, the leaves to request records for), from one result per leaf. Never a denial.

    Rule 1: the tree holds on MET leaves and every span on every MET result passed both stages
    → AUTO_APPROVE. A MET result that also carries a verified span stage 2 didn't accept (a
    near-miss beside a real support, or a refutation stage 2 couldn't confirm) blocks
    approval, so the case goes to a nurse: ESCALATE. The one exception is a REFUTES span
    judged CONTRADICTED: stage 2 read it as supporting the claim, so it refutes nothing.
    Rules 2 to 4 are in `status_outcome`.
    """
    by_id = {r.criterion_id: r for r in results}
    if unknown := {leaf.id for leaf in tree.leaves()} - by_id.keys():
        raise ValueError(f"no result for leaves {sorted(unknown)}")
    status = {cid: r.status for cid, r in by_id.items()}
    result, missing = status_outcome(tree, status, red_flags=red_flags)
    if result == "AUTO_APPROVE" and any(
        r.status == "MET" and any(unconfirmed(e) for e in r.evidence) for r in results
    ):
        return "ESCALATE", []
    return result, missing


def unconfirmed(e: Evidence) -> bool:
    """A span that passed stage 1 but that stage 2 didn't accept, and that might still
    count against approval. A REFUTES span judged CONTRADICTED supports the claim instead."""
    if e.qualifies or (e.stance == "REFUTES" and e.support_verdict == "CONTRADICTED"):
        return False
    return e.stance == "SUPPORTS" or e.span_verified


def satisfying_leaves(node: Criterion, status: Mapping[str, CriterionStatus]) -> list[str]:
    """If `node` holds on MET leaves: the leaves of its first satisfying path (OR: the first
    child that holds; AND: every child). If it doesn't hold: every leaf below it."""
    if not satisfied(node, status):
        return [n.id for n in node.walk() if n.operator == "LEAF"]
    if node.operator == "LEAF":
        return [node.id]
    if node.operator == "OR":
        child = next(c for c in node.children if satisfied(c, status))
        return satisfying_leaves(child, status)
    return [leaf for child in node.children for leaf in satisfying_leaves(child, status)]


def status_outcome(
    tree: CriteriaTree, status: Mapping[str, CriterionStatus], *, red_flags: Collection[str]
) -> tuple[Outcome, list[str]]:
    """The §5 tree walk on statuses alone.

    Rule 1 (without its span check): the tree holds on MET leaves → AUTO_APPROVE.
    Rule 2: every satisfying path blocked by NOT_MET or NEEDS_JUDGMENT → ESCALATE.
    Rule 3 (D-021): a red-flag leaf needs judgment → ESCALATE, never a records request.
    Rule 4: otherwise only records are missing → INSUFFICIENT_DOCUMENTATION.

    `outcome()` adds rule 1's span check; eval/derive.py uses this on gold statuses, whose
    evidence a person has already confirmed.
    """
    flags = check_red_flags(tree, red_flags)
    if unknown := {leaf.id for leaf in tree.leaves()} - status.keys():
        raise ValueError(f"no status for leaves {sorted(unknown)}")
    if satisfied(tree.root, status):
        return "AUTO_APPROVE", []
    missing = missing_for_a_path(tree.root, status)
    if missing is None:
        return "ESCALATE", []
    if any(status[leaf] == "NEEDS_JUDGMENT" for leaf in flags):
        return "ESCALATE", []
    return "INSUFFICIENT_DOCUMENTATION", missing


def case_outcome(
    tree: CriteriaTree, results: Sequence[CriterionResult], *, red_flags: Collection[str],
    stage2: str, confidence: float | None = None, threshold: float | None = None,
) -> tuple[Outcome, list[str]]:  # fmt: skip
    """`outcome` under the stage-2 mode and rule 5.

    - In "advisory" mode (D-047) stage 2's acceptance can't approve: a case that would
      auto-approve escalates, and nothing else changes. "gate" returns only once a verifier
      passes C9.3 and its own record merges.
    - Rule 5 (C10.2, D-055): with a `threshold`, a would-be approval whose structural
      `confidence` is below it escalates. A threshold without a confidence is refused."""
    if stage2 not in STAGE2_MODES:
        raise ValueError(f"stage2 must be one of {STAGE2_MODES}, not {stage2!r}")
    if threshold is not None and confidence is None:
        raise ValueError("rule 5 needs the case's confidence to apply a threshold")
    result, missing = outcome(tree, results, red_flags=red_flags)
    if result == "AUTO_APPROVE" and (
        stage2 == "advisory" or (threshold is not None and confidence < threshold)
    ):
        return "ESCALATE", []
    return result, missing


def missing_items(tree: CriteriaTree, missing: Sequence[str]) -> list[MissingItem]:
    """The records request (D-002): one item per NOT_DOCUMENTED leaf of the path asked for,
    in the tree's order, in Track A's words (`criteria.routing.missing_item`, A8.1).

    A tree with no requests file that matches it (the test fixtures' worlds) names the
    claim instead. A frozen tree must have one: for it, a missing or broken file raises."""
    requests = _requests_for(tree)
    if requests is None:
        return [MissingItem(criterion_id=c, description=f"Records showing: {tree.node(c).claim}")
                for c in missing]  # fmt: skip
    from policylens.criteria import routing  # routing reads ALWAYS_ESCALATE from here

    return [routing.missing_item(tree, c, requests) for c in missing]


def _requests_for(tree: CriteriaTree) -> dict | None:
    """Track A's requests file for this tree, if there is one and it covers the tree. None
    only for a tree that isn't frozen (a test fixture). A tree in Track A's freeze record
    (D-032) whose file is missing or doesn't cover it raises (Track A's review, Nov 17), so a
    broken requests file can't put the claims back in place of Track A's wording unnoticed."""
    from policylens.criteria import routing

    try:
        requests = routing.load_requests(tree.tree_version)
    except ValueError as e:  # no file for this version
        problems = [str(e)]
    else:
        if not (problems := routing.check_requests(tree, requests)):
            return requests
    if _is_frozen(tree):
        raise ValueError(f"tree {tree.tree_version} is frozen (D-032), so its records requests "
                         f"must cover it: {'; '.join(problems)}")  # fmt: skip
    return None


def _is_frozen(tree: CriteriaTree) -> bool:
    """Whether this is the tree Track A froze as its version (`frozen.json`, D-032)."""
    from policylens.config import CRITERIA_DIR

    path = CRITERIA_DIR / "frozen.json"
    if not path.exists():
        return False
    entry = json.loads(path.read_text(encoding="utf-8")).get(tree.tree_version)
    return entry is not None and entry["tree_sha256"] == tree_sha256(tree)


def tree_sha256(tree: CriteriaTree) -> str:
    """A stable hash of the tree's content, for Provenance."""
    return hashlib.sha256(tree.model_dump_json().encode("utf-8")).hexdigest()
