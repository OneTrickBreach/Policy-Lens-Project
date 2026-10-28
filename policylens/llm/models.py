"""Pinned OpenRouter model IDs (D-017), checked against the live model list on 2026-10-28.

Each role comes from a different model family, so the model that writes the notes never
also reads them (D-010). Free endpoints (":free") cost nothing but may log prompts, so only
synthetic or public text is ever sent. A paid ID spends the team's shared credit: the
client refuses one unless the caller passes allow_paid=True.
"""

GENERATOR = "google/gemma-4-31b-it:free"  # Track B: synthetic notes
# On 2026-10-28 the free Gemma endpoint was rate-limited upstream (a pool shared by every
# OpenRouter user). The paid endpoint is the same model on 16 providers, about $0.10/M in
# and $0.34/M out: under $1 for all ~520 cases. Using it needs the team's OK.
GENERATOR_PAID = "google/gemma-4-31b-it"
# The contract's specification (Appendix A, F2) names Nemotron 3 Super. On 2026-10-28 it has
# no free endpoint ($0.30/M input, $2.40/M output), so it is pinned but paid. Whether to pay,
# or amend the contract to the free Nemotron 3.5 Super, is an open decision for the team.
EXTRACTION = "nvidia/nemotron-3-super-120b-a12b"
EXTRACTION_FREE_CANDIDATE = "nvidia/nemotron-3.5-super-vl:free"
EXTRACTION_FAST = "nvidia/nemotron-3.5-lightning:free"  # fast dev loops (PLAN.md §10.2)
JUDGE = "thinkingmachines/inkling-small:free"  # stage-2 LLM judge, comparison only
# On 2026-10-28 the free Inkling endpoint refused API pipelines (403: "only available on
# agentic harnesses"). The paid one is $0.45/M in, $1.20/M out; the judge sees only a sample.
JUDGE_PAID = "thinkingmachines/inkling-small"

ROLES = {
    "generator": GENERATOR,
    "extraction": EXTRACTION,
    "extraction_free_candidate": EXTRACTION_FREE_CANDIDATE,
    "extraction_fast": EXTRACTION_FAST,
    "judge": JUDGE,
}
PIPELINE_ROLES = ("extraction", "extraction_free_candidate", "extraction_fast", "judge")


def is_free(model_id: str) -> bool:
    return model_id.endswith(":free")


def family(model_id: str) -> str:
    """The vendor prefix, e.g. "google" for google/gemma-4-31b-it:free."""
    return model_id.split("/", 1)[0]
