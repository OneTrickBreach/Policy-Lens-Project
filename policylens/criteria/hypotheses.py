"""Stage 2's hypothesis templates for card F2's baseline trials (C11.1, docs/specs/f2-baseline.md).

The zero-shot NLI baseline reads a span, the premise, against a hypothesis about the patient.
The policy steward fixed three templates before any trial:

- "claim": the leaf's claim, for either stance. The verdict table applies the stance, so a
  refuting span is ENTAILED when the model reads contradiction. That is support-v1 today.
- "negation": the claim for a supporting span. For a refuting span, the steward's negation of
  the claim, from `data/criteria/hypotheses.<tree version>.json`, which must be entailed.
- "framed": the claim behind the file's frame ("The chart shows that ..."), for either stance,
  with the verdict table as for "claim".

Each negation states what a refuting quote shows under rubric v1's NOT_MET, nothing more. So
C15's negation leaves out the half the rubric presumes and never cites (Q15), and C10's says
that no decision depends on the MRI, as "findings won't change the plan" does.

    hypothesis(tree, "C2.conservative_mgmt", "REFUTES", "negation")
"""

import copy
import json
from functools import cache
from pathlib import Path

from policylens.config import CRITERIA_DIR
from policylens.schemas import CriteriaTree

TEMPLATES = ("claim", "negation", "framed")
STANCES = ("SUPPORTS", "REFUTES")


def hypotheses_path(version: str) -> Path:
    return CRITERIA_DIR / f"hypotheses.{version}.json"


@cache
def _load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if set(data) != {"tree_version", "frame", "negations"}:
        raise ValueError(f"{path.name}: expected tree_version, frame and negations, "
                         f"got {sorted(data)}")  # fmt: skip
    if not isinstance(data["frame"], str) or not data["frame"].strip():
        raise ValueError(f"{path.name}: the frame is empty")
    for cid, text in data["negations"].items():
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{path.name}: {cid} has no negation")
    return data


def load_hypotheses(version: str) -> dict:
    """The templates' file for one tree version: a copy of the cached file, so a caller that
    changes it changes nothing for anyone else."""
    path = hypotheses_path(version)
    if not path.exists():
        raise ValueError(f"no hypothesis templates for tree {version} ({path.name})")
    return copy.deepcopy(_load(path))


def check_hypotheses(tree: CriteriaTree, hypotheses: dict) -> list[str]:
    """Problems with a templates file for this tree: a different tree version, a leaf without
    a negation, or a negation for a node that isn't a leaf."""
    problems = []
    if hypotheses["tree_version"] != tree.tree_version:
        problems.append(f"the templates are for tree {hypotheses['tree_version']}, "
                        f"not {tree.tree_version}")  # fmt: skip
    leaves = {leaf.id for leaf in tree.leaves()}
    negated = set(hypotheses["negations"])
    if missing := sorted(leaves - negated):
        problems.append(f"leaves without a negation: {missing}")
    if unknown := sorted(negated - leaves):
        problems.append(f"negations for nodes that aren't leaves of the tree: {unknown}")
    return problems


def hypothesis(
    tree: CriteriaTree, criterion_id: str, stance: str, template: str,
    hypotheses: dict | None = None,
) -> str:  # fmt: skip
    """The hypothesis stage 2 reads a span of this stance against, under one template."""
    if template not in TEMPLATES:
        raise ValueError(f"template must be one of {TEMPLATES}, not {template!r}")
    if stance not in STANCES:
        raise ValueError(f"stance must be one of {STANCES}, not {stance!r}")
    node = tree.node(criterion_id)
    if node.operator != "LEAF":
        raise ValueError(f"{criterion_id} is an {node.operator} node, not a leaf")
    if template == "claim":
        return node.claim
    hypotheses = load_hypotheses(tree.tree_version) if hypotheses is None else hypotheses
    if hypotheses["tree_version"] != tree.tree_version:
        raise ValueError(f"the templates are for tree {hypotheses['tree_version']}, "
                         f"not {tree.tree_version}")  # fmt: skip
    if template == "framed":
        claim = node.claim
        # "The patient ..." reads on after the frame; "MRI ..." keeps its capitals.
        if claim[1:2].islower():
            claim = claim[0].lower() + claim[1:]
        return hypotheses["frame"] + claim
    if stance == "SUPPORTS":
        return node.claim
    if criterion_id not in hypotheses["negations"]:
        raise ValueError(f"no negation for {criterion_id} in tree {tree.tree_version}")
    return hypotheses["negations"][criterion_id]


def target_label(stance: str, template: str) -> str:
    """The NLI label that makes a span of this stance ENTAILED under this template: entailment
    for a supporting span, and for a refuting one read against its negation; otherwise
    contradiction. The opposite label makes it CONTRADICTED; neutral is NOT_ENTAILED."""
    if template not in TEMPLATES:
        raise ValueError(f"template must be one of {TEMPLATES}, not {template!r}")
    if stance not in STANCES:
        raise ValueError(f"stance must be one of {STANCES}, not {stance!r}")
    if stance == "SUPPORTS" or template == "negation":
        return "entailment"
    return "contradiction"
