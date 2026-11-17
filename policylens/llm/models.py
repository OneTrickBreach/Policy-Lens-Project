"""Pinned OpenRouter model IDs (D-017, D-023), checked against the live model list on 2026-10-28.

Each role comes from a different model family, so the model that writes the notes never
also reads them (D-010). Free endpoints (":free") cost nothing but may log prompts, so only
synthetic or public text is ever sent. A paid ID spends the team's shared credit: the
client refuses one unless the caller passes allow_paid=True and the ID has a price ceiling
in ROUTING.
"""

# Track B: synthetic notes. Paid since 2026-10-28 (D-023): the same model on 16 providers,
# about $1 per full generation pass. Each call site still passes allow_paid=True.
GENERATOR = "google/gemma-4-31b-it"
# Free Gemma runs on one Google AI Studio account shared by every OpenRouter user; on
# 2026-10-28 it answered HTTP 429 to every request.
GENERATOR_FREE = "google/gemma-4-31b-it:free"
# The contract's specification (Appendix A, F2) names Nemotron 3 Super. On 2026-10-28 it has
# no free endpoint ($0.30/M input, $2.40/M output), so it is pinned but paid. Whether to pay,
# or amend the contract to the free Nemotron 3.5 Super, is an open decision for the team.
EXTRACTION = "nvidia/nemotron-3-super-120b-a12b"
EXTRACTION_FREE_CANDIDATE = "nvidia/nemotron-3.5-super-vl:free"
EXTRACTION_FAST = "nvidia/nemotron-3.5-lightning:free"  # fast dev loops (PLAN.md §10.2)
# Stage-2 LLM judge, card F2's comparison runs only. Paid since 2026-11-02 (D-041): one
# provider (DeepInfra, fp8), $0.45/M in and $1.20/M out. Measured, F2's 2,000 calls come
# to about $1-2, with a worst case of about $7.
JUDGE = "thinkingmachines/inkling-small"
# On 2026-10-28 the free endpoint refused API pipelines (403: "only available on agentic
# harnesses").
JUDGE_FREE = "thinkingmachines/inkling-small:free"

ROLES = {
    "generator": GENERATOR,
    "extraction": EXTRACTION,
    "extraction_free_candidate": EXTRACTION_FREE_CANDIDATE,
    "extraction_fast": EXTRACTION_FAST,
    "judge": JUDGE,
}
PIPELINE_ROLES = ("extraction", "extraction_free_candidate", "extraction_fast", "judge")

# OpenRouter provider routing for each paid ID the team has approved. `max_price` is dollars
# per million tokens: no provider above it is ever used. The precision floor keeps fp4
# builds of the weights out, for note quality and so reruns land on comparable weights.
# A paid ID missing here is refused, so the open decision above (paid extraction) can't be
# spent on by accident. Routing is not part of the cache key; the provider that answered is
# stored with each response.
ROUTING = {
    GENERATOR: {
        "sort": "price",
        "quantizations": ["bf16", "fp16", "fp8"],
        "max_price": {"prompt": 0.20, "completion": 0.40},
    },
    # D-041: the list price of its one provider. D-057 (Nov 17): that provider now serves fp4
    # only, so the judge alone may use fp4. Every F2 judge run is then fp4 alike, and each
    # response stores the provider that answered.
    JUDGE: {
        "sort": "price",
        "quantizations": ["bf16", "fp16", "fp8", "fp4"],
        "max_price": {"prompt": 0.45, "completion": 1.20},
    },
}


def is_free(model_id: str) -> bool:
    return model_id.endswith(":free")


def family(model_id: str) -> str:
    """The vendor prefix, e.g. "google" for google/gemma-4-31b-it."""
    return model_id.split("/", 1)[0]
