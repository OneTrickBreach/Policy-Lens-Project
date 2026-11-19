"""Card F3's classical row in the eval runner: Track B's model, Track C's hook.

Track B's model (a logistic regression per criterion, card F3) lives in Track B's own module
and is loaded by name (`policylens.plugins`). This module is the hook around it, so the row
differs from B0, B1 and PolicyLens in its model only:
- **The model reads the chart, nothing else.** It gets a `Chart`: the case ID, the request
  date and the documents. Never the case's pool or generator record, which say how the case
  was made (tests/test_blindness.py).
- **Every span it cites goes through stage 1** (`verify.span.check_span`), here, whatever
  the model says about it.
- **The Decision comes from the same tree walk, routing and threshold procedure** as
  PolicyLens's (card F3: "the decision logic is identical in every row"): `decide.leaf_status`,
  then `decide.case_outcome` with rule 5 at the model's own recorded threshold.

The model is an object with:

    name: str    # "classical…", e.g. "classical-f3-v1"
    def read(self, chart: Chart, tree: CriteriaTree) -> Mapping[str, Sequence[Reading]]

`load` names it `<name>@<12 hex of its file's SHA-256>` (`plugins.weights_tag`), and its
verdicts are recorded under `baseline:<that name>` (D-025). `read` gives, for each leaf it
reads, its readings: a span of one of the chart's documents, its stance, whether the model
accepts it, and the model's predicted probability for that verdict. Then, per leaf:
- **an accepted span** that passes stage 1 is the model's own verdict: ENTAILED. Stage-2
  metrics leave it out, as they do B0's and B1's;
- **a span it doesn't accept** is NOT_ENTAILED. The chart says something there, so the leaf
  needs judgment (D-054), never NOT_DOCUMENTED. This is how the model marks an uncertain red
  flag (card F3: two classes closer than its validation margin), which escalates (D-021);
- **no readings**: NOT_DOCUMENTED, so the case gets a records request if the leaf blocks it;
- JUDGMENT and UNRESOLVABLE leaves need judgment whatever is read, as everywhere.

**Confidence** (`classical-confidence-v1`) is card F3's for this row: the lowest predicted
probability on the approval path. That is the lowest score among the accepted readings on the
MET leaves of the satisfying path, and 0 when the tree has no satisfying path. Rule 5 then
escalates a would-be approval below the model's recorded threshold (the row's own file in
`policylens/operating_points/`, read by `decide.thresholds.threshold_for`, chosen on validation
by D-055's rule with `scripts/risk_coverage.py --classical`). A model with no recorded
threshold approves nothing.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal, Protocol

from policylens import decide
from policylens.baselines import BASELINE_PREFIX, git_sha
from policylens.decide import thresholds
from policylens.schemas import (
    SCHEMA_VERSION,
    ConfidenceComponents,
    CriteriaTree,
    CriterionResult,
    Decision,
    Document,
    Evidence,
    PARequest,
    Provenance,
    SourceSpan,
)
from policylens.verify.span import check_span

CONFIDENCE_VERSION = "classical-confidence-v1"
_NAME = re.compile(r"classical[a-z0-9.-]*")


@dataclass(frozen=True)
class Chart:
    """What the classical model may read: the chart and the request date."""

    case_id: str
    requested_on: date
    documents: tuple[Document, ...]


@dataclass(frozen=True)
class Reading:
    """One span the model read for a leaf: its stance, whether the model accepts it, and the
    model's predicted probability for that verdict, in [0, 1]."""

    span: SourceSpan
    stance: Literal["SUPPORTS", "REFUTES"]
    accepted: bool
    score: float


class ClassicalModel(Protocol):
    name: str

    def read(self, chart: Chart, tree: CriteriaTree) -> Mapping[str, Sequence[Reading]]: ...


def check_model(model) -> ClassicalModel:
    """The model, if it has a usable name and a read method."""
    name = getattr(model, "name", None)
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError(f"a classical model is named classical[a-z0-9.-]*, not {name!r}")
    if not callable(getattr(model, "read", None)):
        raise ValueError(f"{name} has no read(chart, tree) method")
    return model


class Named:
    """The loaded model under its weights-tagged name; `read` is the model's own."""

    def __init__(self, model, tag: str):
        self.model, self.name = model, f"{model.name}@{tag}"

    def read(self, chart: Chart, tree: CriteriaTree) -> Mapping[str, Sequence[Reading]]:
        return self.model.read(chart, tree)


def load(spec: str, arg: Path | None) -> Named:
    """The model from `package.module:factory` inside policylens, called with its file."""
    from policylens import plugins

    arg = plugins.require_file(arg, "--classical-arg")
    return Named(check_model(plugins.load(spec, arg)), plugins.weights_tag(arg))


def verifier_of(model: ClassicalModel) -> str:
    """The verifier ID its verdicts are recorded under, and its operating point's key."""
    return f"{BASELINE_PREFIX}{model.name}"


def chart_of(case: PARequest) -> Chart:
    return Chart(case.case_id, case.requested_on, tuple(case.documents))


def evidence_of(leaf_id: str, r: Reading, case: PARequest, verifier: str) -> Evidence:
    if r.stance not in ("SUPPORTS", "REFUTES"):
        raise ValueError(f"{leaf_id}: stance {r.stance!r}")
    if not 0.0 <= r.score <= 1.0:
        raise ValueError(f"{leaf_id}: score {r.score} is outside [0, 1]")
    verified = check_span(r.span, case.documents) is None
    return Evidence(
        criterion_id=leaf_id,
        span=r.span,
        stance=r.stance,
        span_verified=verified,
        support_verdict=("ENTAILED" if r.accepted else "NOT_ENTAILED") if verified else "UNCHECKED",
        support_score=float(r.score) if verified else None,
        verifier=verifier if verified else None,
    )


def components(tree: CriteriaTree, results: Sequence[CriterionResult]) -> ConfidenceComponents:
    """D-005's components on the decision's path: the satisfying path when there is one,
    otherwise the whole tree, as PolicyLens measures them (`decide/confidence.py`). One
    deterministic model has nothing to disagree with, so agreement and consistency are 1."""
    status = {r.criterion_id: r.status for r in results}
    on_path = set(decide.satisfying_leaves(tree.root, status))
    path = [r for r in results if r.criterion_id in on_path]
    typed = sum(tree.node(r.criterion_id).type not in decide.ALWAYS_ESCALATE
                for r in path) / len(path)  # fmt: skip
    met = [e.support_score for r in path if r.status == "MET" for e in r.evidence if e.qualifies]
    return ConfidenceComponents(
        typed_fraction=typed,
        retrieval_agreement=1.0,
        self_consistency=1.0,
        all_spans_verified=all(e.span_verified for r in path for e in r.evidence),
        min_support_score=min(met) if met else None,
    )


def confidence(tree: CriteriaTree, results: Sequence[CriterionResult],
               parts: ConfidenceComponents) -> float:  # fmt: skip
    """The lowest predicted probability on the approval path; 0 with no approval path."""
    status = {r.criterion_id: r.status for r in results}
    if not decide.satisfied(tree.root, status) or parts.min_support_score is None:
        return 0.0
    return parts.min_support_score


def decide_case(
    case: PARequest,
    tree: CriteriaTree,
    model: ClassicalModel,
    *,
    red_flags: Collection[str],
    commit: str | None = None,
    created_at: datetime | None = None,
    threshold: float | None = None,
) -> Decision:
    """`threshold` None is the model's recorded one (none recorded: nothing approves); 0.0
    gives the would-be outcome, for drawing its curve."""
    verifier = verifier_of(model)
    readings = model.read(chart_of(case), tree)
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    if unknown := sorted(set(readings) - leaves.keys()):
        raise ValueError(f"{model.name} read leaves not in tree {tree.tree_version}: {unknown}")
    results = []
    for leaf_id, leaf in leaves.items():
        evidence = [evidence_of(leaf_id, r, case, verifier) for r in readings.get(leaf_id, ())]
        status = decide.leaf_status(leaf, evidence)
        results.append(CriterionResult(criterion_id=leaf_id, status=status, evidence=evidence))
    parts = components(tree, results)
    score = confidence(tree, results, parts)
    tau = thresholds.threshold_for(verifier) if threshold is None else threshold
    # Its verdicts are its own, not stage 2's, so D-047's advisory mode doesn't apply: "gate".
    result, missing = decide.case_outcome(tree, results, red_flags=red_flags, stage2="gate",
                                          confidence=score, threshold=tau)  # fmt: skip
    return Decision(
        case_id=case.case_id,
        outcome=result,
        criterion_results=results,
        confidence=score,
        confidence_components=parts,
        missing_documentation=decide.missing_items(tree, missing),
        provenance=Provenance(
            schema_version=SCHEMA_VERSION,
            tree_version=tree.tree_version,
            tree_sha256=decide.tree_sha256(tree),
            git_sha=commit or git_sha(),
            models={"classical": verifier},
            prompt_versions={
                "confidence": CONFIDENCE_VERSION,
                "threshold": "recorded" if threshold is None else repr(threshold),
            },
            created_at=created_at or datetime.now(UTC),
        ),
    )
