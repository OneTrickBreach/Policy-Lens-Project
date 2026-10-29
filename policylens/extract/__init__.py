"""Span extraction (PLAN.md §5 ②): LLM output is EvidenceCandidates only, checked by stage 1."""

from policylens.extract.spans import (
    PROMPT_VERSION,
    Extraction,
    Parsed,
    Passage,
    extract,
    parse,
)

__all__ = ["PROMPT_VERSION", "Extraction", "Parsed", "Passage", "extract", "parse"]
