"""The review report wireframe (A8.2): one Decision rendered as a static HTML page.

A mock for the A11.1 report, rendered from a real Decision, its case and the criteria tree. It
shows every rule's verbatim policy clause, and each leaf's type and status. Each quote is shown
in its context, with its two checks kept apart (acceptance criterion 3): check 1, found word for
word in this chart (stage 1); check 2, does what it claims (stage 2). Each quote is also marked
in its source document. The override control is a placeholder; A11.1 makes it live and logs it.

    uv run python -m policylens.api.report --decisions DECISIONS.jsonl --cases CASES.jsonl \\
        --case-id lbp-0627d55c4a --tree data/criteria/criteria_tree.v0.json \\
        --red-flags data/criteria/red_flags.v0.json --out web/wireframe/<name>.html

This only shows a Decision; it decides nothing. There is no denial outcome (D-001).
"""

import argparse
import html
import json
import sys
from pathlib import Path
from string import Template

from policylens import decide
from policylens.config import REPO_ROOT
from policylens.criteria import tree as tree_mod
from policylens.schemas import CriteriaTree, Criterion, Decision, Evidence, PARequest

WEB_DIR = REPO_ROOT / "web"
TEMPLATE = WEB_DIR / "templates" / "review.html"
STYLES = WEB_DIR / "static" / "review.css"
CONTEXT = 120  # characters of the document shown on each side of a quote

OUTCOMES = {  # the three outcomes, in the storyboards' words (E6.4)
    "AUTO_APPROVE": (
        "Approved",
        "Every rule on an approval path is met, by quotes that passed both checks.",
    ),  # fmt: skip
    "ESCALATE": ("For a nurse", "A nurse reviews this case and decides."),
    "INSUFFICIENT_DOCUMENTATION": (
        "Records requested",
        "The office is asked for the records below; the case runs again when they arrive.",
    ),  # fmt: skip
}
STATUS = {"MET": "Met", "NOT_MET": "Not met", "NOT_DOCUMENTED": "Not documented",
          "NEEDS_JUDGMENT": "Needs judgment"}  # fmt: skip
CHECK_2 = {"ENTAILED": "yes", "NOT_ENTAILED": "no", "UNCHECKED": "not checked",
           "CONTRADICTED": "no: it points the other way"}  # fmt: skip
STANCE = {"SUPPORTS": "Supports the rule", "REFUTES": "Refutes the rule"}

esc = html.escape


def _doc_label(doc) -> str:
    first = doc.text.split("\n", 1)[0].strip()
    return f"{doc.kind}: {first[:70]}{'…' if len(first) > 70 else ''}"


def _placed(ev: Evidence, docs: dict) -> bool:
    """The quote sits at its offsets in its document, so it can be shown there."""
    doc = docs[ev.span.document_id]
    return ev.span_verified and doc.text[ev.span.start_char : ev.span.end_char] == ev.span.quote


def _highlight(text: str, spans: list[tuple[int, int, str]], prefix: str) -> tuple[str, dict]:
    """The text as HTML: every character inside a quote is marked, darker where quotes overlap,
    and each quote's start carries its own anchor, so a link lands exactly on that quote."""
    cuts = sorted({0, len(text)} | {s for s, _, _ in spans} | {e for _, e, _ in spans})
    starts: dict[int, list] = {}
    for n, (start, _, key) in enumerate(sorted(spans)):
        starts.setdefault(start, []).append((key, f"{prefix}-q{n}"))
    out, anchors = [], {}
    for a, b in zip(cuts, cuts[1:], strict=False):
        for key, anchor in starts.get(a, []):
            out.append(f'<span id="{anchor}"></span>')
            anchors[key] = anchor
        depth = sum(s <= a and b <= e for s, e, _ in spans)
        piece = esc(text[a:b])
        out.append(f'<mark class="depth-{min(depth, 2)}">{piece}</mark>' if depth else piece)
    return "".join(out), anchors


def _context(text: str, start: int, end: int) -> str:
    """The quote marked inside the text around it."""
    lo, hi = max(0, start - CONTEXT), min(len(text), end + CONTEXT)
    return ("…" * (lo > 0) + esc(text[lo:start]) + "<mark>" + esc(text[start:end]) + "</mark>"
            + esc(text[end:hi]) + "…" * (hi < len(text)))  # fmt: skip


def _outline(node: Criterion, status: dict) -> str:
    if node.operator == "LEAF":
        s = status[node.id]
        return (f'<li><a href="#{esc(node.id)}">{esc(node.id)}</a> '
                f'<span class="chip {s}">{STATUS[s]}</span></li>')  # fmt: skip
    kids = "".join(_outline(c, status) for c in node.children)
    return (f'<li><details><summary>{esc(node.id)} <span class="muted">{node.operator}</span>'
            f'</summary><div class="label">Policy clause · LCD L34220</div><blockquote>'
            f"{esc(node.text)}</blockquote></details><ul>{kids}</ul></li>")  # fmt: skip


def _evidence(ev: Evidence, docs: dict, anchors: dict, key: str, judgment: bool) -> str:
    doc = docs[ev.span.document_id]
    link = (f' · <a href="#{anchors[key]}">show in the chart</a>' if key in anchors
            else " · <em>not found at its offsets</em>")  # fmt: skip
    check_2 = CHECK_2[ev.support_verdict]
    if ev.support_score is not None:
        check_2 += f" ({ev.support_score:.2f}, {esc(ev.verifier or '')})"
    if judgment:
        counts = "Shown to the nurse: this rule always needs judgment."
    elif ev.qualifies:
        counts = "Counts toward the status."
    else:
        counts = "Doesn't count: it didn't pass both checks."
    context = ""
    if key in anchors:
        context = (f'<div class="label">In context</div><div class="doc">'
                   f"{_context(doc.text, ev.span.start_char, ev.span.end_char)}</div>")  # fmt: skip
    return (f'<div class="evidence"><div class="label">{STANCE[ev.stance]} · '
            f"{esc(_doc_label(doc))}{link}</div>"
            f'<p class="quote">“{esc(ev.span.quote)}”</p>{context}'
            '<div class="checks"><div class="check"><strong>Check 1</strong> · found word for '
            f"word in this chart: {'yes' if ev.span_verified else 'no'}</div>"
            f'<div class="check"><strong>Check 2</strong> · does what it claims: {check_2}</div>'
            f'</div><p class="counts">{counts}</p></div>')  # fmt: skip


def _leaf(leaf: Criterion, result, docs: dict, anchors: dict, red_flags: set) -> str:
    s = result.status
    judgment = leaf.type in decide.ALWAYS_ESCALATE
    tags = [f'<span class="chip">{leaf.type.value.upper()}</span>']
    tags += ['<span class="chip">RED FLAG</span>'] if leaf.id in red_flags else []
    src = leaf.policy_source
    parts = [f'<section class="panel" id="{esc(leaf.id)}"><div class="leaf-head">'
             f"<h3>{esc(leaf.id)}</h3>{''.join(tags)}"
             f'<span class="chip {s}">{STATUS[s]}</span></div>',
             f'<div class="label">Policy clause · LCD L34220, characters {src.start_char}–'
             f"{src.end_char}</div><blockquote>{esc(leaf.text)}</blockquote>",
             f'<div class="label">What is checked</div><p>{esc(leaf.claim)}</p>']  # fmt: skip
    if judgment:
        parts.append('<p class="muted">This rule always needs a nurse\'s judgment.</p>')
    for i, ev in enumerate(result.evidence):
        parts.append(_evidence(ev, docs, anchors, f"{leaf.id}#{i}", judgment))
    if not result.evidence:
        parts.append('<p class="muted">No quote was found for this rule.</p>')
    if result.rejected:
        reasons = ", ".join(sorted({r.reason for r in result.rejected}))
        parts.append(f'<p class="muted">{len(result.rejected)} quote(s) dropped at check 1 '
                     f"({esc(reasons)}).</p>")  # fmt: skip
    parts.append('<div class="override" aria-disabled="true"><label>Your call <select disabled>'
                 "<option>Agree with the system</option><option>Override: met</option>"
                 "<option>Override: not met</option><option>Override: not documented</option>"
                 '</select></label><label>Reason <input disabled placeholder="Required for an '
                 'override"></label><p class="muted">Wireframe only: A11.1 makes this live, '
                 "and every override is logged (acceptance criterion 7).</p></div>"
                 "</section>")  # fmt: skip
    return "".join(parts)


def _why(decision: Decision, tree: CriteriaTree, status: dict) -> str:
    """For an escalation, what holds the case, read from the statuses (never a guess)."""
    if decision.outcome != "ESCALATE":
        return ""
    if decide.satisfied(tree.root, status):
        # Rule 1's span check (decide.outcome): a MET rule that also cites a quote stage 2
        # didn't accept blocks the approval. That quote isn't what the approval rests on.
        results = {r.criterion_id: r for r in decision.criterion_results}
        blocked = [esc(leaf.id) for leaf in tree.leaves() if status[leaf.id] == "MET"
                   and any(decide.unconfirmed(e) for e in results[leaf.id].evidence)]  # fmt: skip
        if not blocked:
            return ""
        verb = "is" if len(blocked) == 1 else "are"
        return (f"<p>{', '.join(blocked)} {verb} met, but also cite{'s' * (verb == 'is')} a "
                "quote the second check didn't accept, so a nurse decides.</p>")  # fmt: skip
    held = [f"{esc(leaf.id)} ({STATUS[status[leaf.id]].lower()})" for leaf in tree.leaves()
            if status[leaf.id] in ("NOT_MET", "NEEDS_JUDGMENT")]  # fmt: skip
    return f"<p>Rules not met or needing judgment: {', '.join(held)}.</p>" if held else ""


def render(decision: Decision, case: PARequest, tree: CriteriaTree, red_flags=()) -> str:
    """The review page for one Decision. Raises if the Decision isn't for this case or tree,
    or cites a document the case doesn't have."""
    if decision.case_id != case.case_id:
        raise ValueError(f"the decision is for {decision.case_id}, not {case.case_id}")
    if decision.provenance.tree_sha256 != decide.tree_sha256(tree):
        raise ValueError(f"the decision was made on another tree than {tree.tree_version}")
    results = {r.criterion_id: r for r in decision.criterion_results}
    if missing := [leaf.id for leaf in tree.leaves() if leaf.id not in results]:
        raise ValueError(f"the decision has no result for {missing}")
    docs = {d.document_id: d for d in case.documents}
    for r in decision.criterion_results:
        for ev in r.evidence:
            if ev.span.document_id not in docs:
                raise ValueError(f"{r.criterion_id} cites {ev.span.document_id}, which isn't "
                                 f"in case {case.case_id}")  # fmt: skip

    spans: dict[str, list] = {}
    for leaf in tree.leaves():
        for i, ev in enumerate(results[leaf.id].evidence):
            if _placed(ev, docs):
                spans.setdefault(ev.span.document_id, []).append(
                    (ev.span.start_char, ev.span.end_char, f"{leaf.id}#{i}")
                )
    marked, anchors = {}, {}
    for n, doc in enumerate(case.documents):
        if doc.document_id in spans:
            marked[doc.document_id], found = _highlight(doc.text, spans[doc.document_id], f"d{n}")
            anchors |= found

    status = {cid: r.status for cid, r in results.items()}
    title, meaning = OUTCOMES[decision.outcome]
    c, p = decision.confidence_components, decision.provenance
    weakest = (f", weakest support among the quotes the decision relies on "
               f"{c.min_support_score:.2f}" if c.min_support_score is not None else "")  # fmt: skip
    body = [f'<main><h1>Review · case {esc(case.case_id)}</h1><p class="muted">Lumbar spine MRI, '
            f"requested {case.requested_on.isoformat()} · synthetic data only</p>",
            f'<section class="panel banner {decision.outcome}"><div class="outcome">{title}</div>'
            f"<p>{meaning}</p>{_why(decision, tree, status)}<p class=\"muted\">Structural "
            f"confidence {decision.confidence:.2f}: typed {c.typed_fraction:.2f}, retrieval "
            f"agreement {c.retrieval_agreement:.2f}, self-consistency {c.self_consistency:.2f}, "
            f"all quotes found {'yes' if c.all_spans_verified else 'no'}{weakest}. Built from "
            "the case's structure, never from a model's own estimate (D-005).</p>"
            "</section>"]  # fmt: skip
    if decision.missing_documentation:
        items = "".join(f"<li><strong>{esc(m.criterion_id)}</strong>: {esc(m.description)}</li>"
                        for m in decision.missing_documentation)  # fmt: skip
        body.append(f'<h2>Records requested</h2><section class="panel"><ul>{items}</ul></section>')
    body.append(f'<h2>The rules</h2><section class="panel tree"><ul>{_outline(tree.root, status)}'
                "</ul></section>")  # fmt: skip
    body += [_leaf(leaf, results[leaf.id], docs, anchors, set(red_flags)) for leaf in tree.leaves()]

    body.append("<h2>The chart</h2>")
    for doc in case.documents:
        if doc.document_id in marked:
            body.append(f'<section class="panel"><div class="label">{esc(_doc_label(doc))}</div>'
                        f'<div class="doc">{marked[doc.document_id]}</div></section>')  # fmt: skip
    others = [d for d in case.documents if d.document_id not in marked]
    if others:
        rows = "".join(f'<details><summary>{esc(_doc_label(d))}</summary><div class="doc">'
                       f"{esc(d.text)}</div></details>" for d in others)  # fmt: skip
        body.append(f'<section class="panel"><div class="label">{len(others)} more documents, '
                    f"not quoted</div>{rows}</section>")  # fmt: skip

    models = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in p.models.items())
    prompts = ", ".join(f"{esc(k)} {esc(v)}" for k, v in p.prompt_versions.items()) or "none"
    body.append(f"<footer><table>{models}<tr><th>tree</th><td>{p.tree_version} "
                f"({p.tree_sha256[:12]})</td></tr><tr><th>prompts</th><td>{prompts}</td></tr>"
                f"<tr><th>run</th><td>git {p.git_sha[:10]}, {p.created_at.isoformat()}</td></tr>"
                "</table><p>Wireframe (A8.2): a static mock rendered from a real Decision. The "
                "full report is A11.1.</p></footer></main>")  # fmt: skip

    page = Template(TEMPLATE.read_text(encoding="utf-8"))
    css = STYLES.read_text(encoding="utf-8")
    return page.substitute(title=esc(f"Review · {case.case_id}"), css=css, body="\n".join(body))


def _find(path: Path, case_id: str, model):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and json.loads(line).get("case_id") == case_id:
            return model.model_validate_json(line)
    raise ValueError(f"{case_id} isn't in {path}")


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--decisions", type=Path, required=True, help="a decisions.jsonl from a run")
    p.add_argument("--cases", type=Path, required=True, help="the cases JSONL the run read")
    p.add_argument("--case-id", required=True)
    p.add_argument("--tree", type=Path, required=True, help="the tree the run used")
    p.add_argument("--red-flags", type=Path, required=True, help="that tree's red-flag file")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    decision = _find(args.decisions, args.case_id, Decision)
    case = _find(args.cases, args.case_id, PARequest)
    tree = tree_mod.load_tree(args.tree)
    red_flags = json.loads(args.red_flags.read_text(encoding="utf-8"))
    if red_flags["tree_version"] != tree.tree_version:
        raise ValueError(f"the red flags are for tree {red_flags['tree_version']}, "
                         f"not {tree.tree_version}")  # fmt: skip
    page = render(decision, case, tree, red_flags["red_flags"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {args.out} ({decision.outcome}, {len(decision.criterion_results)} rules)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
