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

Card F2's 12 prompt versions (C11.1's trials, brought forward to the row freeze): four
wordings of the instructions, each with 0, 3 or 6 worked examples from silver-train
(`judge_examples.v1.json`, drawn once by `scripts/judge_examples.py` and committed, so a
version's text never depends on data read at run time). Every version keeps the same rules
on what the model sees: the items only, no stance, rubric or guideline text, and the same
JSON answer. The base wording with no examples is `judge-v0`, the default.
"""

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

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


ANSWER = """Answer with JSON only, one entry per item, in exactly this shape:
{"verdicts": [{"item": 1, "label": "ENTAILS"}]}"""

# The four wordings card F2's trials compare. Each says only how to read a passage against a
# claim, in general terms; none carries the stance, the rubric or any guideline's text.
WORDINGS = {
    "base": SYSTEM.removesuffix(ANSWER).rstrip("\n"),
    "careful": SYSTEM.removesuffix(ANSWER).rstrip("\n")
    + """
5. Read negation exactly: "no", "denies" or "negative for" a finding shows the finding is \
absent, and only that finding.
6. A plan, recommendation, referral or question shows only that it was planned, \
recommended, referred or asked, not that it happened.
7. Read time exactly: a stated duration or date shows only what it states, and a past \
episode isn't the present one unless the passage says so.""",
    "strict": """\
You check evidence for a utilization-review nurse, as a natural-language inference task. \
Each item gives a claim about a patient and a passage from that patient's chart.

Rules:
1. "ENTAILS" only if a careful reader would conclude from the passage alone that the claim \
is true for this patient.
2. "CONTRADICTS" only if a careful reader would conclude from the passage alone that the \
claim is false for this patient.
3. "NEITHER" otherwise, including a passage on the same topic that doesn't settle it. When \
unsure, answer "NEITHER".
4. Each item stands alone: use only its own passage.""",
    "brief": """\
For each item, say whether the chart passage shows the claim about the patient is true \
("ENTAILS"), shows it is false ("CONTRADICTS"), or settles neither ("NEITHER"). Judge each \
item on its own passage only.""",
}
SHOTS = (0, 3, 6)
EXAMPLES_PATH = Path(__file__).with_name("judge_examples.v1.json")


@dataclass(frozen=True)
class Prompt:
    """One prompt version: its name and its system message."""

    version: str
    system: str


@cache
def examples() -> tuple[dict, ...]:
    """The committed worked examples, in order: labels alternate, so the first 3 hold one of
    each and the first 6 two of each."""
    data = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    return tuple(data["examples"])


def _with_examples(wording: str, k: int) -> str:
    if not k:
        return WORDINGS[wording]
    lines = ["", "Worked examples, from other patients' charts:"]
    for x in examples()[:k]:
        lines += ["", f"Claim: {x['claim']}", f"Passage: {x['passage']}", f"Label: {x['label']}"]
    return WORDINGS[wording] + "\n".join(lines)


def prompt(wording: str = "base", shots: int = 0) -> Prompt:
    """Card F2's prompt version for one wording and example count. base with 0 is judge-v0."""
    if wording not in WORDINGS or shots not in SHOTS:
        raise ValueError(f"wording must be one of {sorted(WORDINGS)} and shots one of {SHOTS}")
    if (wording, shots) == ("base", 0):
        return Prompt(PROMPT_VERSION, SYSTEM)
    return Prompt(f"judge-v1-{wording}-k{shots}", f"{_with_examples(wording, shots)}\n\n{ANSWER}")


def prompt_versions() -> list[Prompt]:
    """The 12 versions card F2's trials compare, in a fixed order."""
    return [prompt(w, k) for w in WORDINGS for k in SHOTS]


DEFAULT = Prompt(PROMPT_VERSION, SYSTEM)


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


def verifier_id(n: int, version: str = PROMPT_VERSION) -> str:
    return f"{models.JUDGE}@{version}:n={n}"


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


def build_messages(items: Sequence[Item], version: Prompt = DEFAULT) -> list[dict]:
    lines = []
    for item in items:
        lines += [f"Item {item.n}", f"Claim: {item.claim}", f"Passage: {item.premise}", ""]
    return [
        {"role": "system", "content": version.system},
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
    version: Prompt = DEFAULT,
) -> Sample:
    """One paid call for one case's items (D-041), under one prompt version. A failed call
    or an unreadable answer is reported in `failed`; an unreadable or truncated one is sent
    again once first.

    A missing cache entry offline, the daily free limit and a paid-model refusal (including
    the run's spending cap) are raised instead: they would fail every case alike."""
    messages = build_messages(items, version)
    call = client.generate if client is not None else generate

    def attempt(seed: int | None) -> tuple[Sample, bool]:
        """The sample, and whether its failure is one a new draw can fix."""
        try:
            r = call(
                messages,
                role="judge",
                prompt_version=version.version,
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
    version: Prompt = DEFAULT,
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
                     seed=None if i == 0 else i, version=version)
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
                            verifier=verifier_id(n, version.version)))  # fmt: skip
    return Judgment(out, items, samples)
