"""Card F3's classical row in the eval runner: Track B's model, Track C's hook.

Track B's model (a logistic regression per criterion, card F3) lives in Track B's own module
and is loaded by name (`policylens.plugins`). This module is the hook around it, so the row
differs from B0, B1 and PolicyLens in its model only:
- **The model reads the chart, nothing else.** It gets a `Chart`: the case ID, the request
  date and the documents. Never the case's pool or generator record, which say how the case
  was made (tests/test_blindness.py).
- **Every span it cites goes through stage 1** (`verify.span.check_span`), here, whatever
  the model says about it.
- **The Decision comes from the same tree walk and routing** as every other system
  (`decide.leaf_status`, `decide.outcome`; card F3: "the same tree-walk and routing code").

The model is an object with:

    name: str    # "classical-…", e.g. "classical-f3-v1"; its verdicts are "baseline:<name>"
    def read(self, chart: Chart, tree: CriteriaTree) -> Mapping[str, Sequence[Reading]]

`read` gives, for each leaf it reads, its readings: a span of one of the chart's documents,
its stance, whether the model accepts it, and the model's score for it. Then, per leaf:
- **an accepted span** that passes stage 1 is the model's own verdict: ENTAILED, under the
  `baseline:` verifier ID (D-025). Stage-2 metrics leave it out, as they do B0's and B1's;
- **a span it doesn't accept** (below its validation margin) is NOT_ENTAILED. The chart says
  something there, so the leaf needs judgment (D-054), never NOT_DOCUMENTED;
- **no readings**: NOT_DOCUMENTED, so the case gets a records request if the leaf blocks it;
- JUDGMENT and UNRESOLVABLE leaves need judgment whatever is read, as everywhere.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal, Protocol

from policylens import decide
from policylens.baselines import BASELINE_PREFIX, git_sha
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
    model's score for that verdict, in [0, 1]."""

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


def load(spec: str, arg: Path | None = None) -> ClassicalModel:
    """The model from `package.module:factory` inside policylens (`plugins.load`)."""
    from policylens import plugins

    return check_model(plugins.load(spec, arg))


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


def decide_case(
    case: PARequest,
    tree: CriteriaTree,
    model: ClassicalModel,
    *,
    red_flags: Collection[str],
    commit: str | None = None,
    created_at: datetime | None = None,
) -> Decision:
    verifier = f"{BASELINE_PREFIX}{model.name}"
    readings = model.read(chart_of(case), tree)
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    if unknown := sorted(set(readings) - leaves.keys()):
        raise ValueError(f"{model.name} read leaves not in tree {tree.tree_version}: {unknown}")
    results = []
    for leaf_id, leaf in leaves.items():
        evidence = [evidence_of(leaf_id, r, case, verifier) for r in readings.get(leaf_id, ())]
        status = decide.leaf_status(leaf, evidence)
        results.append(CriterionResult(criterion_id=leaf_id, status=status, evidence=evidence))
    result, missing = decide.outcome(tree, results, red_flags=red_flags)
    automatable = [leaf for leaf in leaves.values() if leaf.type not in decide.ALWAYS_ESCALATE]
    typed = len(automatable) / len(leaves)
    spans = [e for r in results for e in r.evidence]
    return Decision(
        case_id=case.case_id,
        outcome=result,
        criterion_results=results,
        confidence=typed,  # B0's: a baseline has no structural confidence of its own
        confidence_components=ConfidenceComponents(
            typed_fraction=typed,
            retrieval_agreement=1.0,  # one deterministic model: nothing to disagree with
            self_consistency=1.0,
            all_spans_verified=all(e.span_verified for e in spans),
            min_support_score=min(
                (e.support_score for e in spans if e.support_score is not None), default=None
            ),
        ),
        missing_documentation=decide.missing_items(tree, missing),
        provenance=Provenance(
            schema_version=SCHEMA_VERSION,
            tree_version=tree.tree_version,
            tree_sha256=decide.tree_sha256(tree),
            git_sha=commit or git_sha(),
            models={"classical": verifier},
            prompt_versions={},
            created_at=created_at or datetime.now(UTC),
        ),
    )
