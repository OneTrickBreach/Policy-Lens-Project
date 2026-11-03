"""PolicyLens v0 end to end: the Nov 3 Pipeline skeleton (PLAN.md §5, Phase 3).

    hybrid retrieval, reranked → 3 extraction samples → stage 1 → stage 2 (NLI) → §5 tree walk

Per criterion, the evidence is the union of what the samples found: if any sample cites a
refutation that stage 2 confirms, it counts. Each sample's own status is also computed, to
measure self-consistency (§5): when the samples disagree about a red-flag leaf, that leaf
needs judgment (rule 3, D-021). A sample whose call failed is left out; with no sample left,
every criterion needs a person. Dropped or unattributable items follow B1's rule
(baselines/b1_naive.py): what the answer said and we couldn't use is never read as silence.

Confidence is structural (D-005). v0 records the components and their minimum, and sets no
threshold: rule 5 and the operating point are C10.2's.

v2 (D-043): every reading also cites, by code, each line holding the episode's onset under
four weeks before the request as refuting a temporal leaf, for the onset check to verify.
v1 put those lines among the extractor's passages instead, and it still never cited them.

v3 (D-047): stage 2 is advisory. C9.3 found it disagrees with gold support labels on far
more than 10% of spans (43% on round-1 gold validation, 56% on silver), so by C9.3's rule
its acceptance can no longer approve a case: a case that would auto-approve goes to a nurse
instead, with every verdict shown. Its rejections still send cases to a nurse, and nothing
else changes. `stage2="gate"` restores approval once a verifier passes C9.3 (C10.3).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from policylens import decide
from policylens.baselines import git_sha
from policylens.extract.spans import (
    PROMPT_VERSION,
    SAMPLE_TEMPERATURE,
    Extraction,
    extract_samples,
)
from policylens.llm import models
from policylens.retrieval.chunk import units
from policylens.retrieval.hybrid import HybridRetriever
from policylens.schemas import (
    SCHEMA_VERSION,
    ConfidenceComponents,
    CriteriaTree,
    CriterionResult,
    CriterionStatus,
    CriterionType,
    Decision,
    Evidence,
    EvidenceCandidate,
    MissingItem,
    PARequest,
    Provenance,
    RejectedCandidate,
)
from policylens.verify.nli import NLIScorer
from policylens.verify.span import verify_candidate
from policylens.verify.support import STAGE2_VERSION, verify_support
from policylens.verify.temporal import record_start, too_recent

PIPELINE_VERSION = "pipeline-v3"
STAGE2_MODES = ("gate", "advisory")
STAGE2_MODE = "advisory"  # D-047: C9.3's measurement, Nov 3


def onset_citations(case: PARequest, tree: CriteriaTree) -> list[EvidenceCandidate]:
    """For each temporal leaf, a REFUTES citation of every sentence or line holding the
    episode's onset under four weeks before the request, found by code (D-043).

    On the 40 silver validation cases (Nov 3) the extractor cited none of these lines, in all
    14 cases that have one. Retrieval never put one in C2's top 5, and the extractor still
    ignored it when it was added to C2's passages (pipeline-v1). So the onset check had
    nothing to read. Stage 1 checks these citations like any other, and stage 2's onset check
    verifies them, so the review report names the rule that settled them."""
    temporal = [leaf.id for leaf in tree.leaves() if leaf.type == CriterionType.TEMPORAL]
    out = []
    for d in case.documents if temporal else []:
        for s, e in units(d.text, len(d.text) + 1):
            if too_recent(d.span(s, e), d, case.requested_on):
                s = record_start(d, s)  # "Condition: Sciatica ..." with its "Onset:" line
                out += [EvidenceCandidate(criterion_id=leaf, document_id=d.document_id,
                                          quote=d.text[s:e], start_char=s, end_char=e,
                                          stance="REFUTES") for leaf in temporal]  # fmt: skip
    return out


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
    samples (first occurrence of each), which spans each sample produced, the (criterion,
    stance) of each sample's rejected citations, and the distinct rejections."""
    documents = {d.document_id: d for d in case.documents}
    union: dict[tuple, Evidence] = {}
    per_sample: list[set[tuple]] = []
    rejected_for: list[set[tuple[str, str]]] = []
    rejected: dict[tuple, RejectedCandidate] = {}
    for sample in samples:
        mine, lost, accepted = set(), set(), set()
        for candidate in sample.candidates:
            result = verify_candidate(candidate, documents, accepted)
            if isinstance(result, Evidence):
                key = _identity(result)
                union.setdefault(key, result)
                mine.add(key)
            elif result.reason != "duplicate":
                c = result.candidate
                lost.add((c.criterion_id, c.stance))
                rejected.setdefault((c.criterion_id, c.document_id, c.quote, result.reason), result)
        per_sample.append(mine)
        rejected_for.append(lost)
    return union, per_sample, rejected_for, list(rejected.values())


# A rejected citation of this stance would have changed this status, so it needs a person.
_LOST_MATTERS = {
    "NOT_DOCUMENTED": {"SUPPORTS", "REFUTES"},
    "MET": {"REFUTES"},
    "NOT_MET": {"SUPPORTS"},
}


def _status(
    leaf, evidence, samples: Sequence[Extraction], lost: set[tuple[str, str]]
) -> CriterionStatus:
    """A criterion the answers said something about that we couldn't use needs a person.

    - B1's rule (baselines/b1_naive.py): a dropped item for this criterion, or an item naming
      no known criterion, in any of `samples`.
    - A citation stage 1 rejected (`lost`: a paraphrase, a quote from nowhere), whenever its
      stance could have changed the status: any lost citation of a criterion that reads
      NOT_DOCUMENTED, a lost refutation of one that reads MET, a lost support of one that
      reads NOT_MET. The model claimed to see something we can't check: a doubtful red flag
      sent for records is what D-021 forbids, a paraphrased refutation read as silence is
      the collapse D-002 forbids, and a paraphrased refutation beside a real support must
      not approve. So a person looks.
    """
    if any(s.unattributed for s in samples) or any(leaf.id in s.dropped for s in samples):
        return "NEEDS_JUDGMENT"
    status = decide.leaf_status(leaf, evidence)
    stances = {stance for cid, stance in lost if cid == leaf.id}
    if stances & _LOST_MATTERS.get(status, set()):
        return "NEEDS_JUDGMENT"
    return status


class Pipeline:
    def __init__(
        self,
        retriever: HybridRetriever,
        nli: NLIScorer,
        *,
        role: str = ROLE,
        samples: int = 3,
        mode: str = "hybrid_reordered",  # D-039
        client=None,
        stage2: str = STAGE2_MODE,
    ):
        if stage2 not in STAGE2_MODES:
            raise ValueError(f"stage2 must be one of {STAGE2_MODES}, not {stage2!r}")
        self.retriever, self.nli, self.role = retriever, nli, role
        self.samples, self.mode, self.client = samples, mode, client
        self.stage2 = stage2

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
        cited = onset_citations(case, tree)  # every reading gets the rule's citations
        usable = [replace(s, candidates=[*s.candidates, *cited]) for s in samples
                  if not s.failed]  # fmt: skip
        union, per_sample, rejected_for, rejected = _stage_1(usable, case)
        keys = list(union)
        scored = dict(zip(keys, verify_support([union[k] for k in keys], tree, case, self.nli),
                          strict=True))  # fmt: skip
        lost_any = set().union(*rejected_for) if rejected_for else set()

        results, statuses = [], {}
        for leaf in tree.leaves():
            mine = [scored[k] for k in keys if k[0] == leaf.id]
            statuses[leaf.id] = [
                _status(leaf, [scored[k] for k in sample_keys if k[0] == leaf.id], [s], lost)
                for s, sample_keys, lost in zip(usable, per_sample, rejected_for, strict=True)
            ]
            if not usable:
                status = "NEEDS_JUDGMENT"  # every call failed: nobody has read the chart
            else:
                status = _status(leaf, mine, usable, lost_any)
                seen = set(statuses[leaf.id])
                if leaf.id in flags and len(seen) > 1 and seen & {"MET", "NEEDS_JUDGMENT"}:
                    status = "NEEDS_JUDGMENT"  # rule 3: the samples disagree on a red flag
                if status == "MET" and statuses[leaf.id].count("MET") < 2:
                    # Until C10.2 sets a confidence threshold, a criterion is MET only when at
                    # least two samples read it MET: no approval rests on a single reading.
                    status = "NEEDS_JUDGMENT"
            results.append(CriterionResult(
                criterion_id=leaf.id, status=status, evidence=mine,
                rejected=[r for r in rejected if r.candidate.criterion_id == leaf.id],
            ))  # fmt: skip
        outcome, missing = decide.outcome(tree, results, red_flags=flags)
        if self.stage2 == "advisory" and outcome == "AUTO_APPROVE":
            outcome = "ESCALATE"  # D-047: stage 2's acceptance can't approve; a nurse does

        # Structural confidence (D-005), on the leaves of the path the decision rests on:
        # the satisfying path when there is one, otherwise the whole tree.
        final = {r.criterion_id: r.status for r in results}
        path = [tree.node(cid) for cid in decide.satisfying_leaves(tree.root, final)]
        typed = sum(leaf.type not in decide.ALWAYS_ESCALATE for leaf in path) / len(path)
        agree = sum(retrieved.agreement[leaf.id] for leaf in path) / len(path)
        consistent = (
            sum(len(set(statuses[leaf.id])) == 1 for leaf in path) / len(path)
            if len(usable) >= 2
            else 0.0  # one sample can't show consistency
        )
        on_path = {leaf.id for leaf in path}
        met_scores = [e.support_score for r in results
                      if r.criterion_id in on_path and r.status == "MET"
                      for e in r.evidence if e.qualifies]  # fmt: skip
        min_support = min(met_scores) if met_scores else None
        no_rejections = not ({cid for cid, _ in lost_any} & on_path)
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
                all_spans_verified=no_rejections,  # every citation on the path passed stage 1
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
                    "retrieval": f"{self.mode} {self.retriever.name}",
                    "stage2": self.nli.name,
                },
                prompt_versions={
                    "extraction": PROMPT_VERSION,
                    "extraction_sampling": f"{self.samples} samples: 0 at the model default, "
                    f"then temperature {SAMPLE_TEMPERATURE} with seeds 1-{self.samples - 1}",
                    "stage2": STAGE2_VERSION,
                    "stage2_mode": self.stage2,
                    "pipeline": PIPELINE_VERSION,
                },
                created_at=created_at or datetime.now(UTC),
            ),  # fmt: skip
        )
        return PipelineResult(decision, samples, statuses, len(rejected), retrieved.agreement)

    def run(self, cases: Sequence[PARequest], tree: CriteriaTree, **kwargs) -> list:
        return [self.decide_case(case, tree, **kwargs) for case in cases]
