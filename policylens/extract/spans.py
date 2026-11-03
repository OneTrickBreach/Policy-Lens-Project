"""Span extraction (PLAN.md §5 ②): one LLM call per case, covering every criterion.

The model sees the criteria and numbered passages retrieved from this patient's chart. It
answers with EvidenceCandidates only: criterion, passage, verbatim quote, stance. It is
never asked how sure it is (D-005), and nothing it says counts until stage 1 checks it
(verify/span.py). Quotes are placed inside the passage they came from, so a sentence that
copy-forward text repeats is cited where the model saw it.

B1 uses one sample. C8.2 adds three samples and self-consistency.
"""

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from policylens.llm import (
    CacheMiss,
    DailyLimitError,
    LLMError,
    PaidModelError,
    TruncatedError,
    generate,
)
from policylens.retrieval import Chunk, Hit
from policylens.schemas import CriteriaTree, EvidenceCandidate, PARequest

# v3 (D-042) adds the request date: without it, a line like "Onset: 2025-11-29." can't be read
# against C2's four weeks.
PROMPT_VERSION = "extract-v3"
MAX_TOKENS = 8192
# Reasoning models think before they answer. Unbounded, Nemotron 3.5 Lightning ran past 8,192
# tokens on 2 of the 7 fixture cases (Oct 29), and "low" effort still lost the contradiction
# case. A thinking budget leaves room for the answer.
REASONING = {"max_tokens": 3000}
# An unreadable or truncated answer is sent again once, with seed RETRY_SEED + sample index: a
# new draw and its own cache entry. On Nov 1, 34 of 160 calls on 40 validation cases failed;
# 21 of the answers stopped right after a complete item, without the closing brackets. They
# are never patched: an answer that stopped early may have lost an item (D-002).
RETRY_SEED = 1000

SYSTEM = """\
You help a utilization-review nurse check a prior-authorization request against coverage \
criteria. You read passages from one patient's chart and point to the exact text that shows \
whether each criterion holds.

Rules:
1. Quote exactly. Copy each quote character for character from a single passage: the same \
words, spelling, punctuation and capitals. Never paraphrase, never shorten with "...", never \
join text from two places.
2. Quote the shortest complete sentence or phrase that shows the point.
3. "stance" is "SUPPORTS" if the quote shows the criterion's claim is true for this patient, \
and "REFUTES" if it shows the claim is false.
4. Silence is not refutation. If the passages say nothing about a criterion, give nothing \
for it. Never cite text just because it mentions the topic.
5. Use only the passages given.
6. Each item cites one passage. To cite the same point in two places, give two items.
7. Read every date and duration as of the request date.

Answer with JSON only, in exactly this shape:
{"evidence": [{"criterion_id": "<id>", "passage": "<one passage ID, such as P3>", \
"quote": "<exact text>", "stance": "SUPPORTS"}]}"""
# extract-v1's shape read "passage": "<P1, P2, ...>", and on Nov 1 Nemotron answered with
# lists such as "P1, P4" for 19 items on 5 train cases (and 7 blanks), all dropped. v2 asks
# for one ID, and the parser reads a list or a blank where the quote sits at one place.


@dataclass(frozen=True)
class Passage:
    pid: str  # "P1", "P2", ...: what the model refers to
    chunk: Chunk


@dataclass
class Parsed:
    """What the parser made of an answer. A dropped item is not silence: `dropped` names the
    criteria that lost one, and `unattributed` counts items whose criterion is unknown, which
    could have been about any criterion. Callers must not read those as "no evidence"."""

    candidates: list[EvidenceCandidate]
    problems: list[str] = field(default_factory=list)  # what was dropped from the answer, why
    dropped: set[str] = field(default_factory=set)
    unattributed: int = 0
    resolved: list[str] = field(default_factory=list)  # kept items whose passage field was read
    nothing: list[str] = field(default_factory=list)  # items with no quote and no stance


@dataclass
class Extraction:
    candidates: list[EvidenceCandidate]
    problems: list[str] = field(default_factory=list)
    failed: str | None = None  # the call or the parse failed outright, after any retry
    model: str | None = None
    cached: bool = False
    usage: dict = field(default_factory=dict)
    dropped: set[str] = field(default_factory=set)  # see Parsed
    unattributed: int = 0
    resolved: list[str] = field(default_factory=list)  # see Parsed
    nothing: list[str] = field(default_factory=list)  # see Parsed
    retried: str | None = None  # why the first attempt failed, when it was sent again


def number_passages(retrieved: Mapping[str, Sequence[Hit]]) -> list[Passage]:
    """Every retrieved chunk once, in the order first retrieved, numbered P1, P2, ..."""
    seen: dict[str, Chunk] = {}
    for hits in retrieved.values():
        for hit in hits:
            seen.setdefault(hit.chunk.chunk_id, hit.chunk)
    return [Passage(f"P{i}", chunk) for i, chunk in enumerate(seen.values(), start=1)]


def build_messages(
    tree: CriteriaTree,
    retrieved: Mapping[str, Sequence[Hit]],
    passages: Sequence[Passage],
    requested_on: date | None = None,
) -> list[dict]:
    pid_of = {p.chunk.chunk_id: p.pid for p in passages}
    lines = [] if requested_on is None else [f"Request date: {requested_on.isoformat()}", ""]
    lines.append("Criteria:")
    for leaf in tree.leaves():
        first = [pid_of[h.chunk.chunk_id] for h in retrieved.get(leaf.id, [])]
        lines.append(f'- {leaf.id}: {leaf.claim} (policy text: "{leaf.text}")')
        if first:
            lines.append(f"  Passages to check first: {', '.join(first)}")
    lines += ["", "Passages:"]
    for p in passages:
        lines += [f"[{p.pid}]", p.chunk.text, ""]
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "\n".join(lines).rstrip() + "\n"},
    ]


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def _json_payload(text: str):
    """The answer's one JSON object; prose around it is ignored.

    An answer with a second JSON object is ambiguous: Nemotron sent two on one fixture
    sample (Oct 29), and an echoed `{"evidence": []}` before the real answer would read as
    silence if only the first counted. So two objects is an unreadable answer."""
    text = _FENCE.sub("", _THINK.sub("", text).strip()).strip()
    start = text.find("{")
    if start == -1:
        raise ValueError("no JSON object in the answer")
    decoder = json.JSONDecoder()
    obj, end = decoder.raw_decode(text, start)
    rest = text.find("{", end)
    while rest != -1:
        try:
            decoder.raw_decode(text, rest)
        except json.JSONDecodeError:
            rest = text.find("{", rest + 1)
            continue
        raise ValueError("more than one JSON object in the answer")
    return obj


_PID = re.compile(r"\bP\d+\b", re.IGNORECASE)


def _read_passage(given, quote: str, passages: Sequence[Passage]) -> tuple[str | None, str]:
    """A passage field that isn't one known ID: a list ("P1, P4", or a JSON list) or a blank.
    The quote is placed if it sits at exactly one place in the chart among the passages named,
    or among all of them for a blank. Overlapping chunks can hold the same place twice, which
    counts once. Anything else is dropped, as before: (None, why), else (ID, what was read)."""
    if given is None:  # no "passage" key at all: 10 items on the same 5 cases under extract-v2
        named, blank = [], True
    elif isinstance(given, list) and all(isinstance(x, str) for x in given):
        named, blank = [x.strip().upper() for x in given], not given
    elif isinstance(given, str):
        named, blank = [m.upper() for m in _PID.findall(given)], not given.strip()
    else:
        return None, f"unknown passage {given!r}"
    known = {p.pid: p for p in passages}
    pool = list(passages) if blank else [known[x] for x in dict.fromkeys(named) if x in known]
    if not pool or not quote:
        return None, f"unknown passage {given!r}"
    places: dict[tuple[str, int], str] = {}
    for p in pool:
        at = p.chunk.text.find(quote)
        if at != -1:
            places.setdefault((p.chunk.document_id, p.chunk.start + at), p.pid)
    if len(places) != 1:
        return None, f"unknown passage {given!r}: the quote is at {len(places)} places in it"
    [pid] = places.values()
    return pid, f"passage {given!r} read as {pid}, the one place holding the quote"


_ITEM_KEYS = {"criterion_id", "passage", "quote", "stance"}


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in ("", "none"))


def _says_nothing(item: dict) -> bool:
    """An item in the asked-for shape with no quote and no stance. Nemotron writes one for a
    criterion it found nothing for: 59 of 865 items on 40 validation cases (Nov 1). It cites
    nothing and claims nothing, so it is silence, whatever its passage field says. An item with
    a stance or a quote, or with other keys, is still dropped: it may have been a refutation."""
    return set(item) <= _ITEM_KEYS and _blank(item.get("quote")) and _blank(item.get("stance"))


def parse(text: str, leaf_ids: Sequence[str], passages: Sequence[Passage]) -> Parsed:
    """Candidates from the model's answer, and a note for everything dropped. Raises
    ValueError if the answer isn't the JSON asked for."""
    data = _json_payload(text)
    items = data.get("evidence") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError('the answer has no "evidence" list')
    by_pid = {p.pid: p.chunk for p in passages}
    leaves = set(leaf_ids)
    # Models shorten "C2.conservative_mgmt" to "C2". A short form is read only when it names
    # exactly one leaf.
    short = Counter(leaf.split(".", 1)[0] for leaf in leaves if "." in leaf)
    aliases = {leaf.split(".", 1)[0]: leaf for leaf in leaves
               if "." in leaf and short[leaf.split(".", 1)[0]] == 1}  # fmt: skip
    out = Parsed([])

    def drop(n: int, why: str, cid=None) -> None:
        out.problems.append(f"item {n}: {why}")
        if cid is None:
            out.unattributed += 1
        else:
            out.dropped.add(cid)

    for n, item in enumerate(items):
        if not isinstance(item, dict):
            drop(n, "not an object")
            continue
        if _says_nothing(item):
            out.nothing.append(f"item {n}: {item.get('criterion_id')!r}, no quote and no stance")
            continue
        cid, pid, quote = item.get("criterion_id"), item.get("passage"), item.get("quote")
        stance = item.get("stance")
        if isinstance(cid, str) and cid.strip() not in leaves:
            cid = aliases.get(cid.strip(), cid)
        cid = cid.strip() if isinstance(cid, str) else cid
        if not isinstance(cid, str) or cid not in leaves:
            drop(n, f"unknown criterion {cid!r}")  # C8.2: dropped before stage 1
            continue
        pid = pid.strip() if isinstance(pid, str) else pid
        stance = stance.strip().upper() if isinstance(stance, str) else stance
        read = None
        if not isinstance(pid, str) or pid not in by_pid:
            text = quote.strip() if isinstance(quote, str) else ""
            pid, read = _read_passage(pid, text, passages)
        if pid is None:
            drop(n, read, cid)
        elif not isinstance(quote, str) or not quote.strip():
            drop(n, "empty quote", cid)
        elif stance not in ("SUPPORTS", "REFUTES"):
            drop(n, f"stance {stance!r}", cid)
        else:
            if read is not None:
                out.resolved.append(f"item {n}: {read}")
            chunk, quote = by_pid[pid], quote.strip()
            at = chunk.text.find(quote)
            start = chunk.start + at if at != -1 else None
            out.candidates.append(
                EvidenceCandidate(
                    criterion_id=cid,
                    document_id=chunk.document_id,
                    quote=quote,
                    start_char=start,
                    end_char=None if start is None else start + len(quote),
                    stance=stance,
                )
            )
    return out


def extract(
    case: PARequest,
    tree: CriteriaTree,
    retrieved: Mapping[str, Sequence[Hit]],
    *,
    role: str,
    sample_index: int = 0,
    temperature: float | None = None,
    seed: int | None = None,
    client=None,
    tree_sha256: str | None = None,
) -> Extraction:
    """One extraction call for one case. A failed call or an unreadable answer is reported in
    `failed`, never turned into "no evidence": the caller must not read it as silence. An
    unreadable or truncated answer is sent again once first (RETRY_SEED); `retried` says why.

    A missing cache entry offline, the daily free limit and a paid-model refusal are raised
    instead, because they would fail every case alike and corrupt a whole run."""
    passages = number_passages(retrieved)
    if not passages:
        return Extraction([], failed=None)  # nothing retrieved: nothing to cite
    messages = build_messages(tree, retrieved, passages, case.requested_on)
    call = client.generate if client is not None else generate

    def attempt(seed: int | None) -> tuple[Extraction, bool]:
        """The extraction, and whether its failure is one a new draw can fix."""
        try:
            r = call(
                messages,
                role=role,
                prompt_version=PROMPT_VERSION,
                sample_index=sample_index,
                temperature=temperature,
                seed=seed,
                max_tokens=MAX_TOKENS,
                reasoning=REASONING,
                criteria_hash=tree_sha256,
                document_hashes=[d.sha256 for d in case.documents],
            )
        except (CacheMiss, DailyLimitError, PaidModelError):
            raise
        except LLMError as e:
            return Extraction([], failed=f"{type(e).__name__}: {e}"), isinstance(e, TruncatedError)
        try:
            p = parse(r.text, [leaf.id for leaf in tree.leaves()], passages)
        except (ValueError, json.JSONDecodeError) as e:
            return Extraction([], failed=f"unparseable answer: {e}", model=r.model_served,
                              cached=r.cached, usage=r.usage), True  # fmt: skip
        return Extraction(p.candidates, p.problems, None, r.model_served, r.cached, r.usage,
                          p.dropped, p.unattributed, p.resolved, p.nothing), False  # fmt: skip

    out, again = attempt(seed)
    if again:
        first = out.failed
        out, _ = attempt(RETRY_SEED + sample_index)
        out.retried = first
    return out


SAMPLES = 3
SAMPLE_TEMPERATURE = 0.7


def extract_samples(
    case: PARequest,
    tree: CriteriaTree,
    retrieved: Mapping[str, Sequence[Hit]],
    *,
    role: str,
    n: int = SAMPLES,
    client=None,
    tree_sha256: str | None = None,
) -> list[Extraction]:
    """C8.2: `n` extraction samples of the same request, for self-consistency (PLAN.md §5).

    Sample 0 uses B1's sampling settings (the model's default temperature, no seed); it shares
    B1's cache entry only when the prompt is the same, which it isn't once retrieval differs.
    Samples 1 onward run at temperature 0.7, each with its own seed, so that they can disagree
    when the chart is ambiguous. Each sample is cached under its own index."""
    return [
        extract(case, tree, retrieved, role=role, sample_index=i, client=client,
                temperature=None if i == 0 else SAMPLE_TEMPERATURE, seed=None if i == 0 else i,
                tree_sha256=tree_sha256)
        for i in range(n)
    ]  # fmt: skip
