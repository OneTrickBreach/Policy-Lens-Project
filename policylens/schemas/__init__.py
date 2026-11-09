"""The contract layer (PLAN.md §7). Tracks talk to each other only through these models.

Changing a model is a contract change: it goes in its own `schema/` PR, reviewed by every
affected owner, with SCHEMA_VERSION bumped and the JSON Schemas re-exported
(`uv run python -m policylens.schemas.export`).
"""

from policylens.schemas.case import PARequest
from policylens.schemas.criteria import CriteriaTree, Criterion, CriterionType, NodeSignoff
from policylens.schemas.documents import (
    Document,
    DocumentKind,
    PolicyManifest,
    canonical_text,
    make_document_id,
    sha256_text,
)
from policylens.schemas.evidence import (
    Evidence,
    EvidenceCandidate,
    RejectedCandidate,
    Stance,
    SupportVerdict,
)
from policylens.schemas.labels import GoldLabel, LabeledSpan
from policylens.schemas.manifest import InjectionManifest, ManifestCriterion, PlantedSpan
from policylens.schemas.pas import PasClaimResponse, ReviewAction
from policylens.schemas.results import (
    ConfidenceComponents,
    CriterionResult,
    CriterionStatus,
    Decision,
    MissingItem,
    Outcome,
    Provenance,
)
from policylens.schemas.spans import SourceSpan

SCHEMA_VERSION = "1.0.0"

__all__ = [
    "SCHEMA_VERSION",
    "ConfidenceComponents",
    "CriteriaTree",
    "Criterion",
    "CriterionResult",
    "CriterionStatus",
    "CriterionType",
    "Decision",
    "Document",
    "DocumentKind",
    "Evidence",
    "EvidenceCandidate",
    "GoldLabel",
    "InjectionManifest",
    "LabeledSpan",
    "ManifestCriterion",
    "MissingItem",
    "NodeSignoff",
    "Outcome",
    "PARequest",
    "PasClaimResponse",
    "PlantedSpan",
    "PolicyManifest",
    "Provenance",
    "RejectedCandidate",
    "ReviewAction",
    "SourceSpan",
    "Stance",
    "SupportVerdict",
    "canonical_text",
    "make_document_id",
    "sha256_text",
]
