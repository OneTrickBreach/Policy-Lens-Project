"""A12.1: robustness probes. Seeded edits to a case's clinical notes that keep what the notes
say, with every label span carried across (D-063, docs/specs/robustness.md).

Four probes, each applied to every clinical note of a case (`NOTE_SOURCES`):
- `null-v1`: one newline added at the end. Every note gets a new document hash and nothing
  else. Chunks are trimmed of whitespace, so the pipeline's prompts are the logged run's, but
  the LLM cache key includes every document's hash (`llm/cache.py`), so every extraction call
  is made fresh. For the pipeline it is a draw of the noise floor: the same messages, sampled
  again (sample 0 at the model's default temperature with no seed, samples 1 and 2 at 0.7 with
  seeds 1 and 2). So a flip under it is sampling, not the harness. For B0, which calls no
  model, it must reproduce the logged run exactly. The resample arm
  (`scripts/robustness_probes.py`) is a second draw: the unchanged cases with no cached answer.
- `typos-v1`: about one word in 20 of five letters or more gets one typo inside it: two letters
  swapped, one dropped, one doubled, or one replaced by a key beside it. The first and last
  letters are never touched, and nor are digits, so no date, dose or duration changes.
- `reformat-v1`: the layout another template would give. A header on its own line goes inline
  ("Medications: ..."), and an inline one goes on its own line. A list section's items join
  into one line with "; ", and the blank lines between sections close up. No word changes.
- `reorder-v1`: the note's sections in a seeded shuffle, with a title line kept first. No
  word changes.

The imaging order and the rendered record are written by code (forms, not notes), so no probe
touches them. Each edit is an `EditMap` (`policylens/text/edits.py`), and a label span that
can't be carried exactly is refused rather than guessed at.
"""

import random
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence

from policylens.schemas import Document, GoldLabel, PARequest
from policylens.schemas.labels import LabeledSpan
from policylens.text.edits import EditMap, Insert, Keep, Piece, Unmappable

SEED = 20261030
NOTE_SOURCES = ("pcp_visit", "pcp_prior_visit", "pt_progress_note")
CODE_WRITTEN = ("imaging_order",)  # a note-kind document the order code writes

TYPO_RATE = 0.05
TYPO_WORD = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{5,}(?![A-Za-z0-9])")
TYPO_KINDS = ("swap", "drop", "double", "neighbor")
KEY_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
NEIGHBORS = {k: row[max(i - 1, 0) : i] + row[i + 1 : i + 2]
             for row in KEY_ROWS for i, k in enumerate(row)}  # fmt: skip

_CARRIED = r"(?: \(carried forward from \d{4}-\d{2}-\d{2}\))?"
HEADER_LINE = re.compile(rf"[A-Z][A-Za-z]*(?: [A-Za-z]+){{0,5}}{_CARRIED}")  # a line of its own
INLINE_HEADER = re.compile(rf"([A-Z][A-Za-z]*(?: [A-Za-z]+){{0,4}}{_CARRIED}): (?=\S)")
_BLOCK_BREAK = re.compile(r"\n{2,}")
_ENDS_SENTENCE = re.compile(r"[.!?:]\s*$")


def _body_end(text: str) -> int:
    return len(text.rstrip("\n"))


def blocks(text: str) -> list[tuple[int, int]]:
    """The note's sections: runs of text between blank lines, without the trailing newline."""
    end = _body_end(text)
    out, start = [], 0
    for m in _BLOCK_BREAK.finditer(text, 0, end):
        out.append((start, m.start()))
        start = m.end()
    out.append((start, end))
    return [(s, e) for s, e in out if e > s]


def _lines(text: str, start: int, end: int) -> list[tuple[int, int]]:
    out, s = [], start
    while (nl := text.find("\n", s, end)) != -1:
        out.append((s, nl))
        s = nl + 1
    out.append((s, end))
    return out


def null(text: str, rng: random.Random, counts: Counter) -> list[Piece]:
    counts["newlines_added"] += 1
    return [Keep(0, len(text)), Insert("\n")]


def _typo(word: str, rng: random.Random) -> tuple[str, int, int, str]:
    """(kind, start, end, replacement) inside `word`: its first and last letters stay."""
    kind = rng.choice(TYPO_KINDS)
    inner = range(1, len(word) - 1)
    if kind == "swap":
        ks = [k for k in range(1, len(word) - 2) if word[k] != word[k + 1]]
        if ks:
            k = rng.choice(ks)
            return kind, k, k + 2, word[k + 1] + word[k]
        kind = "drop"
    if kind == "neighbor":
        ks = [k for k in inner if NEIGHBORS.get(word[k].lower())]
        if ks:
            k = rng.choice(ks)
            key = rng.choice(NEIGHBORS[word[k].lower()])
            return kind, k, k + 1, key.upper() if word[k].isupper() else key
        kind = "drop"
    k = rng.choice(inner)
    return kind, k, k + 1, (word[k] * 2 if kind == "double" else "")


def typos(text: str, rng: random.Random, counts: Counter) -> list[Piece]:
    pieces: list[Piece] = []
    cursor = 0
    for m in TYPO_WORD.finditer(text):
        counts["words_eligible"] += 1
        if rng.random() >= TYPO_RATE:
            continue
        kind, a, b, new = _typo(m.group(), rng)
        counts[f"typos_{kind}"] += 1
        pieces += [Keep(cursor, m.start() + a), Insert(new)]
        cursor = m.start() + b
    return [*pieces, Keep(cursor, len(text))]


def reformat(text: str, rng: random.Random, counts: Counter) -> list[Piece]:
    pieces: list[Piece] = []
    for n, (s, e) in enumerate(blocks(text)):
        if n:
            pieces.append(Insert("\n"))  # the blank line between sections closes up
            counts["blank_lines_closed"] += 1
        lines = _lines(text, s, e)
        head = text[lines[0][0] : lines[0][1]]
        if len(lines) > 1 and HEADER_LINE.fullmatch(head):
            pieces += [Keep(*lines[0]), Insert(": ")]
            counts["headers_inlined"] += 1
            body = lines[1:]
            if len(body) > 1 and not any(_ENDS_SENTENCE.search(text[a:b]) for a, b in body):
                for i, (a, b) in enumerate(body):
                    pieces += [Insert("; ")] * bool(i) + [Keep(a, b)]
                counts["lists_joined"] += 1
            else:
                pieces.append(Keep(body[0][0], e))
        elif m := INLINE_HEADER.match(text, s, e):
            pieces += [Keep(s, m.end(1)), Insert("\n"), Keep(m.end(), e)]
            counts["headers_split"] += 1
        else:
            pieces.append(Keep(s, e))
    return [*pieces, Keep(_body_end(text), len(text))]


def reorder(text: str, rng: random.Random, counts: Counter) -> list[Piece]:
    bs = blocks(text)
    first = bs[0]
    title = "\n" not in text[first[0] : first[1]] and HEADER_LINE.fullmatch(
        text[first[0] : first[1]]
    )
    fixed, movable = (bs[:1], bs[1:]) if title else ([], bs)
    order = list(range(len(movable)))
    if len(order) > 1:
        rng.shuffle(order)
        if order == sorted(order):
            order = order[1:] + order[:1]
    counts["sections_moved"] += sum(i != j for i, j in enumerate(order))
    pieces: list[Piece] = []
    for n, (s, e) in enumerate([*fixed, *(movable[i] for i in order)]):
        pieces += [Insert("\n\n")] * bool(n) + [Keep(s, e)]
    return [*pieces, Keep(_body_end(text), len(text))]


PROBES: Mapping[str, Callable[[str, random.Random, Counter], list[Piece]]] = {
    "null-v1": null,
    "typos-v1": typos,
    "reformat-v1": reformat,
    "reorder-v1": reorder,
}


def edit(probe: str, text: str, key: str, counts: Counter | None = None) -> EditMap:
    """`text` under `probe`, seeded by `key`."""
    if probe not in PROBES:
        raise ValueError(f"unknown probe {probe!r}; the probes are {sorted(PROBES)}")
    rng = random.Random(f"{probe}|{key}")
    return EditMap.build(
        text, PROBES[probe](text, rng, counts if counts is not None else Counter())
    )


def _owner(doc: Document) -> str:
    """The owner part of `<kind>:<owner_id>:<12 hex>`."""
    return doc.document_id[len(doc.kind) + 1 : -13]


Moved = dict[str, tuple[Document, EditMap]]  # old document ID -> (new document, its map)


def perturb_case(
    case: PARequest, probe: str, seed: int = SEED, counts: Counter | None = None
) -> tuple[PARequest, Moved]:
    """The case with every clinical note under `probe`, and {old document ID: (new document,
    its map)} for each note that changed. The generator record names the probe."""
    counts = counts if counts is not None else Counter()
    docs, moved = [], {}
    for d in case.documents:
        if d.kind == "fhir_resource" or (d.kind == "note" and d.source in CODE_WRITTEN):
            docs.append(d)
            continue
        if d.kind != "note" or d.source not in NOTE_SOURCES:
            raise ValueError(
                f"{d.document_id}: no probe is defined for a {d.kind} from {d.source!r}"
            )
        m = edit(probe, d.text, f"{seed}|{case.case_id}|{d.document_id}", counts)
        if not m.changed:
            docs.append(d)
            continue
        new = Document.build(kind=d.kind, owner_id=_owner(d), text=m.new, source=d.source,
                             case_id=d.case_id, renderer_version=d.renderer_version)  # fmt: skip
        if new.document_id == d.document_id:
            raise ValueError(f"{d.document_id}: the changed text kept its ID")
        docs.append(new)
        moved[d.document_id] = (new, m)
        counts["notes_changed"] += 1
    data = case.model_dump(mode="json")
    data["documents"] = [x.model_dump(mode="json") for x in docs]
    data["generator"] = {**case.generator, "probe": probe}
    return PARequest.model_validate(data), moved


def carry_labels(
    labels: Sequence[GoldLabel], moved: Moved, counts: Counter | None = None
) -> list[GoldLabel]:
    """Each label with its spans in the changed notes carried across; statuses as they were.

    Raises `Unmappable` naming every span that can't be carried (IDs and offsets, no text)."""
    counts = counts if counts is not None else Counter()
    out, refused = [], []
    for g in labels:
        evidence = []
        for e in g.evidence:
            if e.span.document_id not in moved:
                evidence.append(e)
                continue
            doc, m = moved[e.span.document_id]
            s, t = e.span.start_char, e.span.end_char
            if m.old[s:t] != e.span.quote:
                raise ValueError(f"{g.case_id} {g.criterion_id}: a span doesn't quote "
                                 f"{e.span.document_id} at {s}:{t}")  # fmt: skip
            try:
                a, b = m.span(s, t)
            except Unmappable as err:
                refused.append(f"{g.case_id} {g.criterion_id} {e.span.document_id} ({err})")
                continue
            span = doc.span(a, b)
            counts["spans_carried"] += 1
            counts["spans_quote_changed"] += span.quote != e.span.quote
            evidence.append(LabeledSpan(span=span, stance=e.stance, support=e.support))
        data = g.model_dump(mode="json")
        data["evidence"] = [x.model_dump(mode="json") for x in evidence]
        out.append(GoldLabel.model_validate(data))
    if refused:
        raise Unmappable(f"{len(refused)} label spans can't be carried: " + "; ".join(refused))
    return out
