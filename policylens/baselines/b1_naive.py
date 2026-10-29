"""B1: BM25, one LLM extraction call per case, stage 1, and a direct decision (C7.1).

No dense retrieval, no rerank, no stage 2: whatever survives stage 1 is taken at the model's
word, under a baseline verifier ID (D-025). It is the "just ask an LLM" comparison point.

If the extraction call fails, or its answer can't be read, every criterion of that case
needs a person (NEEDS_JUDGMENT), so the case escalates. A failure is never read as silence:
that would turn "we couldn't tell" into a records request (D-002).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from policylens import decide
from policylens.baselines import BASELINE_PREFIX, git_sha
from policylens.extract import PROMPT_VERSION, Extraction, extract
from policylens.llm import models
from policylens.retrieval import BM25Index, Hit, chunk_case
from policylens.schemas import (
    SCHEMA_VERSION,
    ConfidenceComponents,
    CriteriaTree,
    Criterion,
    CriterionResult,
    Decision,
    Evidence,
    MissingItem,
    PARequest,
    Provenance,
)
from policylens.verify.span import verify_candidates

VERIFIER = f"{BASELINE_PREFIX}b1-direct-v1"
ROLE = "extraction_fast"  # free Nemotron 3.5 Lightning (D-017's fast dev loops model)
TOP_K = 5  # passages per criterion


@dataclass
class B1Result:
    decision: Decision
    extraction: Extraction
    rejected: int  # candidates stage 1 turned down


def query_for(leaf: Criterion) -> str:
    return f"{leaf.claim} {leaf.text}"


def retrieve(case: PARequest, tree: CriteriaTree, k: int = TOP_K) -> dict[str, list[Hit]]:
    index = BM25Index(chunk_case(case))
    return {leaf.id: index.search(query_for(leaf), k) for leaf in tree.leaves()}


def _status(leaf: Criterion, evidence: list[Evidence], extraction: Extraction) -> str:
    """A criterion the answer said something about, that we couldn't use, needs a person.

    - The call failed: every criterion.
    - An item for this criterion was dropped (unknown passage, empty quote, bad stance): it
      might have been the refutation, so this criterion, whatever else it got.
    - An item named no known criterion: it could have been about any of them, so every
      criterion that would otherwise read as silence.
    Stage-1 rejections are different: an unverifiable quote is no evidence (§5).
    """
    if extraction.failed or leaf.id in extraction.dropped:
        return "NEEDS_JUDGMENT"
    status = decide.leaf_status(leaf, evidence)
    if extraction.unattributed and status == "NOT_DOCUMENTED":
        return "NEEDS_JUDGMENT"
    return status


def _accepted(e: Evidence) -> Evidence:
    """A span that passed stage 1, with B1's own verdict in place of a stage 2 (D-025)."""
    return Evidence(criterion_id=e.criterion_id, span=e.span, stance=e.stance,
                    span_verified=True, support_verdict="ENTAILED", support_score=1.0,
                    verifier=VERIFIER)  # fmt: skip


def decide_case(
    case: PARequest,
    tree: CriteriaTree,
    *,
    red_flags: Collection[str],
    role: str = ROLE,
    k: int = TOP_K,
    client=None,
    commit: str | None = None,
    created_at: datetime | None = None,
) -> B1Result:
    tree_hash = decide.tree_sha256(tree)
    extraction = extract(
        case, tree, retrieve(case, tree, k), role=role, client=client, tree_sha256=tree_hash
    )
    evidence, rejected = verify_candidates(extraction.candidates, case)
    evidence = [_accepted(e) for e in evidence]
    results = []
    for leaf in tree.leaves():
        mine = [e for e in evidence if e.criterion_id == leaf.id]
        status = _status(leaf, mine, extraction)
        results.append(
            CriterionResult(
                criterion_id=leaf.id,
                status=status,
                evidence=mine,
                rejected=[r for r in rejected if r.candidate.criterion_id == leaf.id],
            )
        )
    outcome, missing = decide.outcome(tree, results, red_flags=red_flags)
    automatable = [leaf for leaf in tree.leaves() if leaf.type not in decide.ALWAYS_ESCALATE]
    typed = len(automatable) / len(tree.leaves())
    decision = Decision(
        case_id=case.case_id,
        outcome=outcome,
        criterion_results=results,
        confidence=typed,
        confidence_components=ConfidenceComponents(
            typed_fraction=typed,
            retrieval_agreement=1.0,  # BM25 only: nothing to agree or disagree with
            self_consistency=1.0,  # one sample
            all_spans_verified=True,  # only stage-1-verified spans are kept as evidence
            min_support_score=1.0 if evidence else None,
        ),
        missing_documentation=[
            MissingItem(criterion_id=cid, description=f"Records showing: {tree.node(cid).claim}")
            for cid in missing
        ],
        provenance=Provenance(
            schema_version=SCHEMA_VERSION,
            tree_version=tree.tree_version,
            tree_sha256=tree_hash,
            git_sha=commit or git_sha(),
            models={"extraction": models.ROLES[role], "b1": VERIFIER},
            prompt_versions={"extraction": PROMPT_VERSION},
            created_at=created_at or datetime.now(UTC),
        ),
    )
    return B1Result(decision, extraction, len(rejected))


def run(cases: Sequence[PARequest], tree: CriteriaTree, **kwargs) -> list[B1Result]:
    return [decide_case(case, tree, **kwargs) for case in cases]
