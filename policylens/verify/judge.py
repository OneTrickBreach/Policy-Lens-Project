"""Stage 2's LLM judge (C8.3, D-041): Inkling Small, card F2's foundation-model candidate.

Comparison only: card F2's runs call it, and the pipeline never does. It reads exactly the
pairs the NLI verifier reads (support.premise_for and the criterion's claim), all of a case's
pairs in one call, and labels each ENTAILS, CONTRADICTS or NEITHER. It never sees the stance,
the retriever's or extractor's reasoning (D-009), the rubric or any guideline text (D-014,
D-020). Each label goes through support's stance table, so every candidate shares one verdict
mapping.

Three samples per case, drawn as extraction draws them. A pair's support_score is the share
of the samples whose verdict is ENTAILED, never a confidence the model states (D-005). Its
verdict is the one more than half the samples return, else NOT_ENTAILED. A pair a sample
gives no readable label for counts as NEITHER in that sample, so with three samples the score
takes card F2's four values (0, 1/3, 2/3, 1). If every sample fails, the evidence stays
UNCHECKED and `failed` says why: a failure is never turned into a verdict.
"""

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from policylens.extract.spans import _json_payload  # the same reader as extraction's answers
from policylens.llm import (
    CacheMiss,
    DailyLimitError,
    LLMError,
    PaidModelError,
    TruncatedError,
    generate,
    models,
)
from policylens.schemas import CriteriaTree, Evidence, PARequest
from policylens.verify.support import _VERDICT, premise_for

PROMPT_VERSION = "judge-v0"  # zero-shot; card F2's few-shot versions are C11.1's
# Bounds a paid call's cost (D-041): the thinking budget plus room for one label per pair.
MAX_TOKENS = 2000
REASONING = {"max_tokens": 1000}
SAMPLES = 3
SAMPLE_TEMPERATURE = 0.7
RETRY_SEED = 1000  # an unreadable or truncated answer is drawn again once, as in extraction
LABELS = {"ENTAILS": "entailment", "CONTRADICTS": "contradiction", "NEITHER": "neutral"}

SYSTEM = """\
You check evidence for a utilization-review nurse. Each item gives a claim about a patient \
and a passage from that patient's chart. Say whether the passage shows the claim is true, \
shows it is false, or does neither.

Rules:
1. "ENTAILS": the passage shows the claim is true for this patient.
2. "CONTRADICTS": the passage shows the claim is false for this patient.
3. "NEITHER": the passage doesn't settle the claim, including when it is only on the same \
topic.
4. Use only the item's own passage. Items don't share context, and nothing outside the \
passage counts.

Answer with JSON only, one entry per item, in exactly this shape:
{"verdicts": [{"item": 1, "label": "ENTAILS"}]}"""


@dataclass(frozen=True)
class Item:
    n: int  # what the model refers to: 1, 2, ...
    premise: str
    claim: str


@dataclass
class Sample:
    """One sample's labels, by item number: "entailment", "contradiction" or "neutral"."""

    labels: dict[int, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)  # items read as NEITHER, and why
    failed: str | None = None  # the call or the parse failed outright, after any retry
    retried: str | None = None  # why the first attempt failed, when it was sent again
    model: str | None = None
    provider: str | None = None
    cached: bool = False
    usage: dict = field(default_factory=dict)


@dataclass
class Judgment:
    evidence: list[Evidence]  # the same evidence, in order, as verify_support returns it
    items: list[Item]
    samples: list[Sample]
    failed: str | None = None  # every sample failed: the evidence is left UNCHECKED


def verifier_id(n: int) -> str:
    return f"{models.JUDGE}@{PROMPT_VERSION}:n={n}"


def items_for(
    evidence: Sequence[Evidence], tree: CriteriaTree, case: PARequest, neighbors: int = 0
) -> tuple[list[Item], dict[int, int]]:
    """The distinct (premise, claim) pairs of the stage-1-verified evidence, numbered in the
    order first seen, and the item number of each such evidence index. Two citations of one
    span for one criterion are one item, whatever their stances."""
    claims = {leaf.id: leaf.claim for leaf in tree.leaves()}
    docs = {d.document_id: d for d in case.documents}
    numbered: dict[tuple[str, str], int] = {}
    item_of = {}
    for i, e in enumerate(evidence):
        if not e.span_verified:
            continue
        if e.criterion_id not in claims:
            raise KeyError(f"evidence for {e.criterion_id}, which isn't a leaf")
        premise = premise_for(e.span, docs[e.span.document_id], neighbors=neighbors)
        pair = (premise, claims[e.criterion_id])
        item_of[i] = numbered.setdefault(pair, len(numbered) + 1)
    return [Item(n, p, c) for (p, c), n in numbered.items()], item_of


def build_messages(items: Sequence[Item]) -> list[dict]:
    lines = []
    for item in items:
        lines += [f"Item {item.n}", f"Claim: {item.claim}", f"Passage: {item.premise}", ""]
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "\n".join(lines).rstrip() + "\n"},
    ]


def _item_number(value) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def parse(text: str, n_items: int) -> Sample:
    """The labels in one answer. An item with no readable label is left out, which counts as
    NEITHER, and noted in `problems`. Raises ValueError if the answer isn't the JSON asked for."""
    data = _json_payload(text)
    entries = data.get("verdicts") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ValueError('the answer has no "verdicts" list')
    out = Sample()
    seen: dict[int, set[str]] = {}
    for k, entry in enumerate(entries):
        n = _item_number(entry.get("item")) if isinstance(entry, dict) else None
        if n is None or not 1 <= n <= n_items:
            out.problems.append(f"entry {k}: unknown item {entry!r}"[:200])
            continue
        label = entry.get("label")
        label = LABELS.get(label.strip().upper()) if isinstance(label, str) else None
        seen.setdefault(n, set()).add(label)
    for n in range(1, n_items + 1):
        labels = seen.get(n, set())
        if not labels:
            out.problems.append(f"item {n}: no label, read as NEITHER")
        elif None in labels:
            out.problems.append(f"item {n}: unknown label, read as NEITHER")
        elif len(labels) > 1:
            out.problems.append(f"item {n}: labeled {sorted(labels)}, read as NEITHER")
        else:
            out.labels[n] = labels.pop()
    return out


def judge_sample(
    case: PARequest,
    items: Sequence[Item],
    *,
    sample_index: int = 0,
    temperature: float | None = None,
    seed: int | None = None,
    client=None,
    tree_sha256: str | None = None,
) -> Sample:
    """One paid call for one case's items (D-041). A failed call or an unreadable answer is
    reported in `failed`; an unreadable or truncated one is sent again once first.

    A missing cache entry offline, the daily free limit and a paid-model refusal (including
    the run's spending cap) are raised instead: they would fail every case alike."""
    messages = build_messages(items)
    call = client.generate if client is not None else generate

    def attempt(seed: int | None) -> tuple[Sample, bool]:
        """The sample, and whether its failure is one a new draw can fix."""
        try:
            r = call(
                messages,
                role="judge",
                prompt_version=PROMPT_VERSION,
                sample_index=sample_index,
                temperature=temperature,
                seed=seed,
                max_tokens=MAX_TOKENS,
                reasoning=REASONING,
                criteria_hash=tree_sha256,
                document_hashes=[d.sha256 for d in case.documents],
                allow_paid=True,  # D-041: the judge has only a paid endpoint
            )
        except (CacheMiss, DailyLimitError, PaidModelError):
            raise
        except LLMError as e:
            return Sample(failed=f"{type(e).__name__}: {e}"), isinstance(e, TruncatedError)
        try:
            out = parse(r.text, len(items))
        except (ValueError, json.JSONDecodeError) as e:
            out, again = Sample(failed=f"unparseable answer: {e}"), True
        else:
            again = False
        out.model, out.provider, out.cached, out.usage = (
            r.model_served,
            r.provider,
            r.cached,
            r.usage,
        )
        return out, again

    out, again = attempt(seed)
    if again:
        first = out.failed
        out, _ = attempt(RETRY_SEED + sample_index)
        out.retried = first
    return out


def combine(stance: str, labels: Sequence[str | None], n: int) -> tuple[str, float]:
    """(verdict, support_score) for one pair from its label in each of `n` samples; None is a
    sample with no readable label for it, which counts as NEITHER."""
    verdicts = [_VERDICT[stance].get(label, "NOT_ENTAILED") for label in labels]
    verdicts += ["NOT_ENTAILED"] * (n - len(verdicts))
    top, count = Counter(verdicts).most_common(1)[0]
    return top if count > n / 2 else "NOT_ENTAILED", verdicts.count("ENTAILED") / n


def verify_support_judge(
    evidence: Sequence[Evidence],
    tree: CriteriaTree,
    case: PARequest,
    *,
    n: int = SAMPLES,
    neighbors: int = 0,
    client=None,
    tree_sha256: str | None = None,
) -> Judgment:
    """`verify_support` with the judge as the verifier: the same evidence, in order, with a
    verdict on every stage-1-verified span. Sample 0 uses the model's default temperature and
    no seed; samples 1 onward run at 0.7 with their own seeds. `neighbors` widens the pairs as
    in premise_for (card F2's runs pass support.F2_NEIGHBORS). No verified span, no call."""
    items, item_of = items_for(evidence, tree, case, neighbors)
    if not items:
        return Judgment(list(evidence), [], [])
    samples = [
        judge_sample(case, items, sample_index=i, client=client, tree_sha256=tree_sha256,
                     temperature=None if i == 0 else SAMPLE_TEMPERATURE,
                     seed=None if i == 0 else i)
        for i in range(n)
    ]  # fmt: skip
    if all(s.failed for s in samples):
        return Judgment(list(evidence), items, samples, failed=samples[-1].failed)
    out = []
    for i, e in enumerate(evidence):
        if i not in item_of:
            out.append(e)
            continue
        labels = [s.labels.get(item_of[i]) for s in samples]
        verdict, score = combine(e.stance, labels, n)
        out.append(Evidence(criterion_id=e.criterion_id, span=e.span, stance=e.stance,
                            span_verified=True, support_verdict=verdict, support_score=score,
                            verifier=verifier_id(n)))  # fmt: skip
    return Judgment(out, items, samples)
