"""An LLM drafts the criteria tree from the policy text (A6.2, spec F1, D-030).

The draft is for the steward to check against, not a tree any run uses: tree v0 comes from
the steward's list (criteria/tree.py). The model sees the criterion taxonomy's rules and the
policy text, never the steward's list, and is never asked how sure it is (D-005). Every
clause it quotes must be verbatim in the policy; offsets aren't asked for.

    uv run python -m policylens.criteria.extract --validation   # prompt work (card F1)
    uv run python -m policylens.criteria.extract --samples 3    # the frozen prompt, full text
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field

from pydantic import ValidationError

from policylens.config import CACHE_DIR, CRITERIA_DIR
from policylens.criteria.tree import load_tree, place
from policylens.ingest import lcd, parse
from policylens.llm import CacheMiss, DailyLimitError, LLMError, PaidModelError, generate
from policylens.schemas import CriteriaTree, Criterion, CriterionType, Document
from policylens.verify.span import check_tree

ROLE = "extraction_free_candidate"  # free Nemotron 3.5 Super (D-030); never Gemma (D-010)
MODEL_NAME = "nemotron-3.5-super"
# Prompt work, Oct 30, on the validation text only (card F1):
# v1 → v2: v1 kept billing and coding rules as leaves, and joined a usual rule and its
#          exception with AND.
# v2 → v3: v2 joined a heading to the next line with a space, so 3 clauses weren't verbatim.
PROMPT_VERSION = "criteria-draft-v3"
MAX_TOKENS = 16000
REASONING = {"max_tokens": 4000}  # room to think, and room left for the answer
SAMPLES = 3
SAMPLE_TEMPERATURE = 0.7
LEAVES = (8, 10)  # PLAN.md §3
DRAFTS_DIR = CRITERIA_DIR / "drafts"
VALIDATION_DIR = CACHE_DIR / "criteria"  # prompt-work answers stay local
VALIDATION_SECTION = "lblAssociatedInformation"  # documentation and repeat imaging only

SYSTEM = """\
You turn a payer's coverage policy into a tree of criteria. A reviewer will check each \
criterion against one patient's chart.

Rules:
1. Each leaf is one condition the chart can show, or fail to show. Use as many leaves as the \
text's conditions need; for a whole policy that is usually 8 to 10.
2. Include only conditions on this patient's need for the test. Leave out rules about billing, \
payment, coding, facilities, equipment or technique.
3. Structure: an AND node needs all of its children, an OR node needs any one. Every AND or OR \
node has at least 2 children. The top node is the root. When the policy states a usual rule \
and an exception to it, make an OR of the two.
4. "clause": copy, character for character, the shortest passage of the policy that states \
the node's condition: the same words, spelling, punctuation, quote marks and capitals. Never \
paraphrase, never shorten with "...", never join text from two places. Line breaks are part \
of the text: a clause lies within one line, or copies several whole consecutive lines with \
the line breaks between them. A heading on its own line is never joined to the next line.
5. "type", for leaves only:
   - "objective": checkable from structured data or explicit text, such as a diagnosis, a \
documented finding or a procedure on record.
   - "temporal": needs duration or date reasoning.
   - "judgment": needs clinical judgment.
   - "unresolvable": the policy text is too vague to check at all.
   Type each criterion from the policy text alone. When in doubt between "temporal" and \
"judgment", choose "judgment".
6. "claim", for leaves only: one declarative sentence about the patient that is true exactly \
when the leaf is met. Keep the clause's scope: never narrower (one example where the policy \
names a category) and never broader.
7. "id": "C<number>.<short_name>", lowercase with underscores, unique; the root is "C0.root".

Answer with JSON only, in exactly this shape:
{"root": {"id": "C0.root", "operator": "AND", "clause": "<exact text>", "children": [\
{"id": "C1.example", "operator": "LEAF", "clause": "<exact text>", "type": "objective", \
"claim": "<one sentence>"}, ...]}}"""


@dataclass
class Draft:
    sample_index: int
    model: str | None = None
    cached: bool = False  # run metadata: not saved, so a replay leaves no diff
    failed: str | None = None  # the call or the parse failed outright
    raw: str | None = None  # the model's answer as sent, so a failure can be read
    answer: dict | None = None
    problems: list[str] = field(default_factory=list)
    leaves: list[dict] = field(default_factory=list)  # placed leaves, for the comparison
    tree: CriteriaTree | None = None


def build_messages(text: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Policy text (Medicare LCD L34220, version 40):\n\n{text}"},
    ]


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def json_payload(text: str) -> dict:
    """The answer's one JSON object. Prose around it is ignored; a second object makes the
    answer ambiguous, so it is refused."""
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
    if not isinstance(obj, dict):
        raise ValueError("the answer is not a JSON object")
    return obj


def read_answer(obj: dict, policy: Document, manifest) -> tuple[list[str], list[dict], object]:
    """(problems, placed leaves, tree or None). A tree is built only from a flawless answer."""
    problems: list[str] = []
    leaves: list[dict] = []

    def node(src, path: str):
        if not isinstance(src, dict):
            problems.append(f"{path}: not a JSON object")
            return None
        cid, op, clause = src.get("id"), src.get("operator"), src.get("clause")
        where = cid if isinstance(cid, str) and cid else path
        if not (isinstance(cid, str) and cid):
            problems.append(f"{where}: no id")
        if op not in ("AND", "OR", "LEAF"):
            problems.append(f"{where}: operator {op!r} isn't AND, OR or LEAF")
        span = None
        if not (isinstance(clause, str) and clause):
            problems.append(f"{where}: no clause")
        elif clause not in policy.text:
            problems.append(f"{where}: clause isn't verbatim in the policy: {clause[:80]!r}")
        else:
            try:  # the tree's own rules: exactly once, and whole lines when it spans lines
                span = place(clause, policy)
            except ValueError as e:
                problems.append(f"{where}: clause can't be placed: {e}")
        kids_src = src.get("children", [])
        if not isinstance(kids_src, list):
            problems.append(f"{where}: children isn't a list")
            kids_src = []
        kids = [node(c, f"{where}/{i}") for i, c in enumerate(kids_src)]
        typ, claim = src.get("type"), src.get("claim")
        if op == "LEAF":
            if typ not in {t.value for t in CriterionType}:
                problems.append(f"{where}: type {typ!r} isn't one of the four")
            if not (isinstance(claim, str) and claim):
                problems.append(f"{where}: no claim")
            if span is not None:
                leaves.append({"id": where, "type": typ, "claim": claim,
                               "start": span.start_char, "end": span.end_char})  # fmt: skip
        if problems or span is None:
            return None
        try:
            return Criterion(id=cid, text=span.quote, policy_source=span, operator=op,
                             type=CriterionType(typ) if op == "LEAF" else None,
                             claim=claim if op == "LEAF" else None,
                             children=kids)  # fmt: skip
        except ValidationError as e:
            problems.append(f"{where}: {e.errors()[0]['msg']}")
            return None

    root = node(obj.get("root"), "root")
    tree = None
    if root is not None and not problems:
        try:
            tree = CriteriaTree(tree_version="v0", policy_id=manifest.id,
                                policy_version=manifest.version,
                                retrieved_on=manifest.retrieved_on,
                                policy_document_id=policy.document_id, root=root,
                                signoffs=[])  # fmt: skip
        except ValidationError as e:
            problems.append(f"tree: {e.errors()[0]['msg']}")
        else:
            if rejected := check_tree(tree, policy):
                problems.append(f"stage 1 rejected: {rejected}")
                tree = None
    return problems, leaves, tree


def draft(policy: Document, manifest, text: str, *, sample_index: int = 0, client=None) -> Draft:
    """One drafted tree. A failed call or an unreadable answer is reported, never hidden."""
    temperature = None if sample_index == 0 else SAMPLE_TEMPERATURE
    seed = None if sample_index == 0 else sample_index
    call = client.generate if client is not None else generate
    result = Draft(sample_index)
    try:
        r = call(build_messages(text), role=ROLE, prompt_version=PROMPT_VERSION,
                 sample_index=sample_index, temperature=temperature, seed=seed,
                 max_tokens=MAX_TOKENS, reasoning=REASONING,
                 document_hashes=[policy.sha256])  # fmt: skip
    except (CacheMiss, DailyLimitError, PaidModelError):
        raise
    except LLMError as e:
        result.failed = f"{type(e).__name__}: {e}"
        return result
    result.model, result.cached, result.raw = r.model_served, r.cached, r.text
    try:
        result.answer = json_payload(r.text)
    except (ValueError, json.JSONDecodeError) as e:
        result.failed = f"unreadable answer: {e}"
        return result
    result.problems, result.leaves, result.tree = read_answer(result.answer, policy, manifest)
    return result


def overlap(a: dict, b) -> float:
    """Shared characters over combined characters: a draft leaf's clause against a node's."""
    shared = max(0, min(a["end"], b.policy_source.end_char)
                 - max(a["start"], b.policy_source.start_char))  # fmt: skip
    union = (a["end"] - a["start"]) + len(b.policy_source.quote) - shared
    return shared / union if union else 0.0


def compare(reference: CriteriaTree, drafts: list[Draft]) -> str:
    """Markdown for the steward: each reference leaf beside its best-matching draft leaf."""
    out = [f"# {MODEL_NAME} drafts compared with tree {reference.tree_version}", "",
           f"Prompt `{PROMPT_VERSION}`, role `{ROLE}`. A draft leaf matches a reference leaf when "
           "their clauses share at least 50% of their combined characters (card F1). Input for "
           "the A7.1 sign-off, not card F1's scored experiment.", ""]  # fmt: skip
    risky = {CriterionType.JUDGMENT.value, CriterionType.UNRESOLVABLE.value}
    for d in drafts:
        out += [f"## Sample {d.sample_index}", ""]
        if d.failed:
            out += [f"**Failed:** {d.failed}", ""]
            continue
        verdict = "a schema-valid tree" if d.tree else f"{len(d.problems)} problem(s)"
        if d.tree and not LEAVES[0] <= len(d.leaves) <= LEAVES[1]:
            verdict += f", but outside the {LEAVES[0]}–{LEAVES[1]} leaves PLAN.md §3 asks for"
        out += [f"Model `{d.model}`, {len(d.leaves)} placed leaves, {verdict}.", ""]
        out += [f"- {p}" for p in d.problems] + ([""] if d.problems else [])
        out += [
            "| Reference leaf | Type | Draft leaf | Draft type | Claims |",
            "|---|---|---|---|---|",
        ]
        used = set()
        for ref in reference.leaves():
            best = max(d.leaves, key=lambda leaf, ref=ref: overlap(leaf, ref), default=None)
            if best is None or overlap(best, ref) < 0.5:
                out.append(f"| `{ref.id}` | {ref.type.value} | none | | {ref.claim} |")
                continue
            used.add(best["id"])
            flag = (" **dangerous typing**" if ref.type.value in risky
                    and best["type"] not in risky else "")  # fmt: skip
            same = "" if best["type"] == ref.type.value else " (differs)"
            out.append(f"| `{ref.id}` | {ref.type.value} | `{best['id']}` | {best['type']}{same}"
                       f"{flag} | v0: {ref.claim}<br>draft: {best['claim']} |")  # fmt: skip
        extra = [leaf for leaf in d.leaves if leaf["id"] not in used]
        out += ["", f"Draft leaves matching no reference leaf: {len(extra)}"]
        out += [f"- `{leaf['id']}` ({leaf['type']}): {leaf['claim']}" for leaf in extra] + [""]
        # A dangerous typing error can hide below the 50% match: an automatable draft leaf
        # whose clause overlaps a JUDGMENT or UNRESOLVABLE reference leaf at all.
        for ref in reference.leaves():
            if ref.type.value not in risky:
                continue
            for leaf in d.leaves:
                if leaf["type"] not in risky and overlap(leaf, ref) > 0:
                    what = f"draft `{leaf['id']}` ({leaf['type']})"
                    out += [f"**Possible dangerous typing:** {what} overlaps `{ref.id}`", ""]
    return "\n".join(out)


def _save(path, d: Draft) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(d) | {"tree": d.tree.model_dump(mode="json") if d.tree else None,
                        "role": ROLE, "prompt_version": PROMPT_VERSION}  # fmt: skip
    del data["cached"]  # whether this run hit the cache isn't part of the draft
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                    newline="\n")  # fmt: skip


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--validation",
        action="store_true",
        help="draft from the Associated Information section only (prompt work)",
    )
    p.add_argument("--samples", type=int, default=1, help=f"how many samples (F1: {SAMPLES})")
    p.add_argument("--sample-offset", type=int, default=0,
                   help="start the sample numbers here, for new samples with new seeds: card "
                        "F1 (Week 9) uses 3, because samples 0-2 are the A6.2 drafts")  # fmt: skip
    args = p.parse_args(argv)  # fmt: skip
    doc, lines = parse.parse_page(parse.pinned_page())
    manifest = lcd.load_manifest()
    policy = doc
    if args.validation:
        # Clauses are placed in the text the model saw, so "exactly once" means once there.
        kept = [ln for ln in lines if ln.source["section"] == VALIDATION_SECTION]
        text = doc.text[min(ln.start for ln in kept) : max(ln.end for ln in kept)]
        policy = Document.build(kind="policy", owner_id=f"{parse.OWNER_ID}-validation",
                                text=text, source=doc.source)  # fmt: skip
    first = args.sample_offset
    print(f"{args.samples} call(s) to {ROLE} on {len(policy.text)} characters, samples "
          f"{first}-{first + args.samples - 1} (cached ones cost none)")  # fmt: skip
    drafts = []
    for i in range(first, first + args.samples):
        d = draft(policy, manifest, policy.text, sample_index=i)
        drafts.append(d)
        where = VALIDATION_DIR if args.validation else DRAFTS_DIR
        name = f"{MODEL_NAME}.{'validation' if args.validation else 'v0'}.s{i}.json"
        _save(where / name, d)
        status = d.failed or (f"schema-valid tree with {len(d.tree.leaves())} leaves" if d.tree
                              else f"{len(d.problems)} problem(s)")  # fmt: skip
        print(f"sample {i}: {status}{' (cached)' if d.cached else ''}")
        for problem in d.problems:
            print(f"  - {problem}")
    if not args.validation:
        report_path = DRAFTS_DIR / ("compare.v0.md" if first == 0 else f"compare.v0.s{first}.md")
        report_path.write_text(compare(load_tree(), drafts), encoding="utf-8", newline="\n")
        print(f"Wrote {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
