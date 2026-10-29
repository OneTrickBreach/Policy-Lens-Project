"""PolicyLens v0 end to end: the Nov 3 Pipeline skeleton (PLAN.md §5, Phase 3).

    hybrid retrieval → 3 extraction samples → stage 1 → stage 2 (NLI) → §5 tree walk

Per criterion, the evidence is the union of what the samples found: if any sample cites a
refutation that stage 2 confirms, it counts. Each sample's own status is also computed, to
measure self-consistency (§5): when the samples disagree about a red-flag leaf, that leaf
needs judgment (rule 3, D-021). A sample whose call failed is left out; with no sample left,
every criterion needs a person. Dropped or unattributable items follow B1's rule
(baselines/b1_naive.py): what the answer said and we couldn't use is never read as silence.

Confidence is structural (D-005). v0 records the components and their minimum, and sets no
threshold: rule 5 and the operating point are C10.2's.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from policylens import decide
from policylens.baselines import git_sha
from policylens.extract.spans import PROMPT_VERSION, Extraction, extract_samples
from policylens.llm import models
from policylens.retrieval.hybrid import HybridRetriever
from policylens.schemas import (
    SCHEMA_VERSION,
    ConfidenceComponents,
    CriteriaTree,
    CriterionResult,
    CriterionStatus,
    Decision,
    Evidence,
    MissingItem,
    PARequest,
    Provenance,
    RejectedCandidate,
)
from policylens.verify.nli import NLIScorer
from policylens.verify.span import verify_candidate
from policylens.verify.support import STAGE2_VERSION, verify_support

PIPELINE_VERSION = "pipeline-v0"
ROLE = "extraction_fast"  # until the team picks PolicyLens's extraction model (D-017)


@dataclass
class PipelineResult:
    decision: Decision
    samples: list[Extraction]
    sample_statuses: dict[str, list[CriterionStatus]]  # criterion → one status per sample
    rejected: int
    agreement: dict[str, float] = field(default_factory=dict)


def _identity(e: Evidence) -> tuple:
    return (e.criterion_id, e.span.document_id, e.span.start_char, e.span.end_char, e.stance)


def _stage_1(samples: Sequence[Extraction], case: PARequest):
    """Each usable sample's candidates through stage 1. Returns the verified spans of all
    samples (first occurrence of each), which spans each sample produced, and the distinct
    rejections."""
    documents = {d.document_id: d for d in case.documents}
    union: dict[tuple, Evidence] = {}
    per_sample: list[set[tuple]] = []
    rejected: dict[tuple, RejectedCandidate] = {}
    for sample in samples:
        mine, accepted = set(), set()
        for candidate in sample.candidates:
            result = verify_candidate(candidate, documents, accepted)
            if isinstance(result, Evidence):
                key = _identity(result)
                union.setdefault(key, result)
                mine.add(key)
            elif result.reason != "duplicate":
                c = result.candidate
                rejected.setdefault((c.criterion_id, c.document_id, c.quote, result.reason), result)
        per_sample.append(mine)
    return union, per_sample, list(rejected.values())


def _status(leaf, evidence, samples: Sequence[Extraction]) -> CriterionStatus:
    """B1's rule for what the answers said that we couldn't use, over every sample."""
    if any(s.unattributed for s in samples) or any(leaf.id in s.dropped for s in samples):
        return "NEEDS_JUDGMENT"
    return decide.leaf_status(leaf, evidence)


class Pipeline:
    def __init__(
        self,
        retriever: HybridRetriever,
        nli: NLIScorer,
        *,
        role: str = ROLE,
        samples: int = 3,
        mode: str = "hybrid_rerank",
        client=None,
    ):
        self.retriever, self.nli, self.role = retriever, nli, role
        self.samples, self.mode, self.client = samples, mode, client

    def decide_case(
        self,
        case: PARequest,
        tree: CriteriaTree,
        *,
        red_flags: Sequence[str],
        commit: str | None = None,
        created_at: datetime | None = None,
    ) -> PipelineResult:
        flags = decide.check_red_flags(tree, red_flags)
        tree_hash = decide.tree_sha256(tree)
        retrieved = self.retriever.retrieve(case, tree, self.mode)
        samples = extract_samples(case, tree, retrieved.hits, role=self.role, n=self.samples,
                                  client=self.client, tree_sha256=tree_hash)  # fmt: skip
        usable = [s for s in samples if not s.failed]
        union, per_sample, rejected = _stage_1(usable, case)
        keys = list(union)
        scored = dict(zip(keys, verify_support([union[k] for k in keys], tree, case, self.nli),
                          strict=True))  # fmt: skip

        results, statuses = [], {}
        for leaf in tree.leaves():
            mine = [scored[k] for k in keys if k[0] == leaf.id]
            statuses[leaf.id] = [
                _status(leaf, [scored[k] for k in sample_keys if k[0] == leaf.id], [s])
                for s, sample_keys in zip(usable, per_sample, strict=True)
            ]
            if not usable:
                status = "NEEDS_JUDGMENT"  # every call failed: nobody has read the chart
            else:
                status = _status(leaf, mine, usable)
                if leaf.id in flags and len(set(statuses[leaf.id])) > 1:
                    status = "NEEDS_JUDGMENT"  # rule 3: the samples disagree on a red flag
            results.append(CriterionResult(
                criterion_id=leaf.id, status=status, evidence=mine,
                rejected=[r for r in rejected if r.candidate.criterion_id == leaf.id],
            ))  # fmt: skip
        outcome, missing = decide.outcome(tree, results, red_flags=flags)

        leaves = tree.leaves()
        typed = sum(leaf.type not in decide.ALWAYS_ESCALATE for leaf in leaves) / len(leaves)
        agree = sum(retrieved.agreement.values()) / len(leaves)
        consistent = (
            sum(len(set(s)) == 1 for s in statuses.values()) / len(leaves)
            if len(usable) >= 2
            else 0.0  # one sample can't show consistency
        )
        met_scores = [e.support_score for r in results if r.status == "MET"
                      for e in r.evidence if e.qualifies]  # fmt: skip
        min_support = min(met_scores) if met_scores else None
        decision = Decision(
            case_id=case.case_id,
            outcome=outcome,
            criterion_results=results,
            # v0: the weakest structural signal; C10.2 sets the real formula and threshold.
            confidence=min(typed, agree, consistent, 1.0 if min_support is None else min_support),
            confidence_components=ConfidenceComponents(
                typed_fraction=typed,
                retrieval_agreement=agree,
                self_consistency=consistent,
                all_spans_verified=all(e.span_verified for r in results for e in r.evidence),
                min_support_score=min_support,
            ),
            missing_documentation=[
                MissingItem(criterion_id=c, description=f"Records showing: {tree.node(c).claim}")
                for c in missing
            ],
            provenance=Provenance(
                schema_version=SCHEMA_VERSION,
                tree_version=tree.tree_version,
                tree_sha256=tree_hash,
                git_sha=commit or git_sha(),
                models={
                    "extraction": models.ROLES[self.role],
                    "retrieval": self.retriever.name,
                    "stage2": self.nli.name,
                },
                prompt_versions={
                    "extraction": PROMPT_VERSION,
                    "stage2": STAGE2_VERSION,
                    "pipeline": PIPELINE_VERSION,
                },
                created_at=created_at or datetime.now(UTC),
            ),  # fmt: skip
        )
        return PipelineResult(decision, samples, statuses, len(rejected), retrieved.agreement)

    def run(self, cases: Sequence[PARequest], tree: CriteriaTree, **kwargs) -> list:
        return [self.decide_case(case, tree, **kwargs) for case in cases]
