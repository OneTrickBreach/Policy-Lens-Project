"""The review report (A11.1, from the A8.2 wireframe): one Decision as a static HTML page.

Rendered from a logged Decision, its case and the criteria tree. It shows every rule's verbatim
policy clause, and each leaf's type and status. Each quote is shown in its context, with its two
checks kept apart (acceptance criterion 3): check 1, found word for word in this chart (stage 1);
check 2, does what it claims (stage 2). Each quote is also marked in its source document.

Served by the service (`api/app.py`, `served=True`), each rule has an override control: the
reviewer's status and a required reason, appended to the review log (acceptance criterion 7,
`api/overrides.py`, D-061). The service's index and review-log pages are here too. A page
written by the command below is the same report, with the control shown but off.

    uv run python -m policylens.api.report --decisions DECISIONS.jsonl --cases CASES.jsonl \\
        --case-id <case_id> --tree data/criteria/criteria_tree.v1.json \\
        --red-flags data/criteria/red_flags.v1.json --out <page>.html

A decision made with stage 2 advisory (its recorded `stage2_mode`) carries card F3's note,
"Decision support only: not approved automatically" (D-064), on its page and on the index.

Structural confidence (D-005) is shown as what it does, the auto-approval gate (A13.2,
D-066): rule 5 reads it before a case may approve on its own (D-055). Advisory, the gate is
"off" and decides nothing; gated, the page compares the score with its verifier's recorded
threshold. A 0 says why, in the case's own terms. The Decision itself is unchanged.

This only shows a Decision; it decides nothing. There is no denial outcome (D-001).
"""

import argparse
import html
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from string import Template
from urllib.parse import quote

from policylens import decide
from policylens.api import pas
from policylens.api.overrides import REASON_MAX, STATUSES, Override
from policylens.config import REPO_ROOT
from policylens.criteria import tree as tree_mod
from policylens.decide import thresholds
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
# Card F3's fallback (field 11), which D-064 applies: stage 2 is advisory, so auto-approval is
# off, and the nurse's queue carries this note. Each decision records the mode it was made in.
ADVISORY = "advisory"
NOT_AUTOMATIC = "Decision support only: not approved automatically."
ADVISORY_NOTE = (f'<p class="advisory"><strong>{NOT_AUTOMATIC}</strong> Stage 2 is advisory, so '
                 "auto-approval is off (D-064): every case goes to a nurse or gets a records "
                 "request.</p>")  # fmt: skip
STATUS = {"MET": "Met", "NOT_MET": "Not met", "NOT_DOCUMENTED": "Not documented",
          "NEEDS_JUDGMENT": "Needs judgment"}  # fmt: skip
CHECK_2 = {"ENTAILED": "yes", "NOT_ENTAILED": "no", "UNCHECKED": "not checked",
           "CONTRADICTED": "no: it points the other way"}  # fmt: skip
STANCE = {"SUPPORTS": "Supports the rule", "REFUTES": "Refutes the rule"}

esc = html.escape


def stage2_mode(decision: Decision) -> str | None:
    """The stage-2 mode the decision was made in (`gate` or `advisory`), as it records it."""
    return decision.provenance.prompt_versions.get("stage2_mode")


def run_mode(decisions: Iterable[Decision]) -> str:
    """The one stage-2 mode a run's decisions record, or `mixed`, or `not recorded`."""
    modes = {stage2_mode(d) for d in decisions}
    if len(modes) > 1:
        return "mixed"
    mode = modes.pop() if modes else None
    return mode or "not recorded"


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


def _control(leaf: Criterion, status: str, logged: Sequence[Override], action: str | None) -> str:
    """The rule's override control, under the overrides already logged for it. With no
    `action` (a page written to a file), the control is shown but off."""
    rows = "".join(f'<li><span class="chip {o.reviewer_status}">{STATUS[o.reviewer_status]}'
                   f"</span> {esc(o.reason)} <span class=\"muted\">· "
                   f"{o.logged_at:%Y-%m-%d %H:%M} UTC</span></li>" for o in logged)  # fmt: skip
    history = (f'<div class="logged"><div class="label">Overrides logged</div><ul>{rows}</ul>'
               "</div>" if logged else "")  # fmt: skip
    if action is None:
        return (f'{history}<div class="override" aria-disabled="true"><label>Your status '
                "<select disabled><option>Agree with the system</option></select></label>"
                '<p class="muted">Open this case in the PolicyLens service to override a rule. '
                "Every override is logged with its reason.</p></div>")  # fmt: skip
    options = "".join(f'<option value="{s}">{STATUS[s]}</option>' for s in STATUSES if s != status)
    return (f'{history}<form class="override" method="post" action="{esc(action)}">'
            f'<input type="hidden" name="criterion_id" value="{esc(leaf.id)}">'
            '<label>Your status <select name="status" required><option value="">Choose…</option>'
            f'{options}</select></label><label class="reason">Reason <textarea name="reason" '
            f'required maxlength="{REASON_MAX}" rows="2" placeholder="What in the chart supports '
            'your status? No names or personal details."></textarea></label>'
            '<button type="submit">Log override</button></form>')  # fmt: skip


def _leaf(leaf: Criterion, result, docs: dict, anchors: dict, red_flags: set,
          logged: Sequence[Override] = (), action: str | None = None) -> str:  # fmt: skip
    s = result.status
    judgment = leaf.type in decide.ALWAYS_ESCALATE
    tags = [f'<span class="chip">{leaf.type.value.upper()}</span>']
    tags += ['<span class="chip">RED FLAG</span>'] if leaf.id in red_flags else []
    if logged:  # the latest override, beside the system's status
        r = logged[-1].reviewer_status
        tags.append(f'<span class="chip reviewer {r}">Reviewer: {STATUS[r]}</span>')
    src = leaf.policy_source
    parts = [f'<section class="panel" id="{esc(leaf.id)}"><div class="leaf-head">'
             f"<h3>{esc(leaf.id)}</h3>{''.join(tags)}"
             f'<span class="chip {s}">System: {STATUS[s]}</span></div>',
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
    parts.append(_control(leaf, s, logged, action) + "</section>")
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
        if not blocked:  # advisory escalates what gating would approve (D-047, D-064)
            return ("<p>Every rule on an approval path is met, but auto-approval is off, so a "
                    "nurse decides.</p>" if stage2_mode(decision) == ADVISORY else "")  # fmt: skip
        verb = "is" if len(blocked) == 1 else "are"
        return (f"<p>{', '.join(blocked)} {verb} met, but also cite{'s' * (verb == 'is')} a "
                "quote the second check didn't accept, so a nurse decides.</p>")  # fmt: skip
    held = [f"{esc(leaf.id)} ({STATUS[status[leaf.id]].lower()})" for leaf in tree.leaves()
            if status[leaf.id] in ("NOT_MET", "NEEDS_JUDGMENT")]  # fmt: skip
    return f"<p>Rules not met or needing judgment: {', '.join(held)}.</p>" if held else ""


ZERO_BECAUSE = {  # confidence-v1 (D-055) is the weakest part, so a part at 0 makes it 0
    "typed_fraction": "every rule on its path needs a person's judgment",
    "retrieval_agreement": "keyword and meaning-based search agreed on no passage for its path's "
                           "rules",
    "self_consistency": "the extraction samples didn't agree on any rule of its path (or fewer "
                        "than two could be read)",
    "min_support_score": "a quote the decision relies on has a support score of 0",
}  # fmt: skip
ZERO_SHORT = {  # the same reasons in a few words, for the index's gate column
    "all_spans_verified": "check 1 dropped a quote",
    "typed_fraction": "judgment rules only",
    "retrieval_agreement": "searches disagree",
    "self_consistency": "readings disagree",
    "min_support_score": "a support score of 0",
}
GATE = "Auto-approval gate"
OFF = "Auto-approval is off (D-064), so here it decides nothing."


def _zero_parts(decision: Decision) -> list[str]:
    """The parts that make a decision's gate score 0 (D-055): a quote on its path dropped at
    check 1 does on its own; otherwise each fractional part at 0. None when it isn't 0."""
    c = decision.confidence_components
    if decision.confidence != 0:
        return []
    if not c.all_spans_verified:
        return ["all_spans_verified"]
    return [name for name in ZERO_BECAUSE if getattr(c, name) == 0]


def _why_zero(decision: Decision) -> str:
    """Why a decision's gate score is 0, from its own parts (D-055), for the reader who sees a
    bare 0.00. The case goes to a person either way."""
    parts = _zero_parts(decision)
    if parts == ["all_spans_verified"]:
        shown = all(e.span_verified for r in decision.criterion_results for e in r.evidence)
        return ("It is 0 because check 1 dropped a quote on the decision's path: in at least one "
                "of the extractor's readings, it cited text check 1 couldn't find word for word "
                "in this chart, so that reading can't be relied on there (D-055)."
                + " Every quote shown passed check 1." * shown)  # fmt: skip
    return f"It is 0 because {' and '.join(ZERO_BECAUSE[n] for n in parts)}." if parts else ""


def _gate_parts(decision: Decision) -> tuple[str, float | None]:
    """The auto-approval gate's state: "off" when the decision was made with stage 2 advisory
    (D-064); otherwise "clears" or "below" its verifier's recorded threshold (rule 5, D-055),
    with that threshold; "" when no threshold is recorded to compare with."""
    if stage2_mode(decision) == ADVISORY:
        return "off", None
    verifier = decision.provenance.models.get("stage2")
    tau = thresholds.threshold_for(verifier) if verifier else math.inf
    if math.isinf(tau):
        return "", None
    return ("clears" if decision.confidence >= tau else "below"), tau


def gate_state(decision: Decision) -> str:
    """The gate in a few words: "off", "clears 0.32", "below 0.32", or ""."""
    state, tau = _gate_parts(decision)
    return f"{state} {tau:.2f}" if tau is not None else state


def _gate(decision: Decision) -> str:
    """The banner's gate: the score, what it does in this run, why it is 0 when it is, and the
    structural confidence's parts (D-005)."""
    c, score = decision.confidence_components, decision.confidence
    state, tau = _gate_parts(decision)
    if state == "off":
        head, then = f"{GATE}: {score:.2f}, off.", f" {OFF}"
    elif state:
        head = f"{GATE}: {score:.2f}, {state} {tau:.2f}."
        then = (f" A case with every rule on an approval path met needs at least {tau:.2f}, its "
                "verifier's recorded threshold, to approve on its own (rule 5, D-055); below it, "
                "a nurse decides.")  # fmt: skip
    else:
        head, then = f"{GATE}: {score:.2f}.", ""
    zero = f" {_why_zero(decision)}" if score == 0 else ""
    weakest = (f", weakest support among the quotes the decision relies on "
               f"{c.min_support_score:.2f}" if c.min_support_score is not None else "")  # fmt: skip
    return (f'<p class="gate"><strong>{head}</strong>{then}{zero}</p>'
            '<p class="muted">The score is the structural confidence (D-005): the weakest of its '
            f"parts, and 0 when check 1 dropped a quote on the decision's path. Typed "
            f"{c.typed_fraction:.2f}, retrieval agreement {c.retrieval_agreement:.2f}, "
            f"self-consistency {c.self_consistency:.2f}{weakest}; a quote on its path dropped at "
            f"check 1: {'no' if c.all_spans_verified else 'yes'}. A gate, not a probability: "
            "built from the case's structure, never from a model's own estimate.</p>")  # fmt: skip


def _gate_cell(decision: Decision) -> str:
    """The index's gate column: the score, the gate's state, and why it is 0 when it is."""
    bits = [f"{decision.confidence:.2f}", gate_state(decision)]
    bits += [ZERO_SHORT[n] for n in _zero_parts(decision)]
    return " · ".join(b for b in bits if b)


def render(decision: Decision, case: PARequest, tree: CriteriaTree, red_flags=(),
           overrides: Sequence[Override] = (), served: bool = False) -> str:  # fmt: skip
    """The review page for one Decision. Raises if the Decision isn't for this case or tree,
    or cites a document the case doesn't have. `overrides` are the case's logged overrides;
    `served` makes the override controls live (the service's page)."""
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
    p = decision.provenance
    action = f"/cases/{quote(case.case_id)}/overrides" if served else None
    logged: dict[str, list[Override]] = {}
    for o in overrides:
        if o.case_id != case.case_id:
            raise ValueError(f"an override for {o.case_id} on the page of {case.case_id}")
        logged.setdefault(o.criterion_id, []).append(o)
    body = [f"<main>{NAV if served else ''}<h1>Review · case {esc(case.case_id)}</h1>"
            f'<p class="muted">Lumbar spine MRI, requested {case.requested_on.isoformat()} · '
            "synthetic data only</p>",
            f'<section class="panel banner {decision.outcome}"><div class="outcome">{title}</div>'
            f"<p>{meaning}</p>{ADVISORY_NOTE if stage2_mode(decision) == ADVISORY else ''}"
            f"{_why(decision, tree, status)}{_gate(decision)}</section>"]  # fmt: skip
    if decision.missing_documentation:
        items = "".join(f"<li><strong>{esc(m.criterion_id)}</strong>: {esc(m.description)}</li>"
                        for m in decision.missing_documentation)  # fmt: skip
        body.append(f'<h2>Records requested</h2><section class="panel"><ul>{items}</ul></section>')
    body.append(f'<h2>The rules</h2><section class="panel tree"><ul>{_outline(tree.root, status)}'
                "</ul></section>")  # fmt: skip
    body += [_leaf(leaf, results[leaf.id], docs, anchors, set(red_flags), logged.get(leaf.id, ()),
                   action) for leaf in tree.leaves()]  # fmt: skip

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
                f"</table><p>{esc(pas.NOTICE)}</p></footer></main>")  # fmt: skip
    return _page(f"Review · {case.case_id}", "\n".join(body))


NAV = '<nav class="nav"><a href="/">All cases</a> · <a href="/log">Review log</a></nav>'
HOW_TO = (  # for a reviewer who has never seen PolicyLens (acceptance criterion 9)
    "<ol><li>Open a case. Its banner says what PolicyLens recommends, and why.</li>"
    "<li>Each rule shows the policy's own words, the rule's type, and the quotes PolicyLens found "
    "in the chart. Every quote carries two separate checks: found word for word in the chart, and "
    "does what it claims. <em>Show in the chart</em> jumps to the quote in its document.</li>"
    "<li>If you read a rule differently, choose your status, say why, and log it. Your override "
    "goes into the review log; it changes no decision.</li></ol>"
)


def _page(title: str, body: str) -> str:
    page = Template(TEMPLATE.read_text(encoding="utf-8"))
    css = STYLES.read_text(encoding="utf-8")
    return page.substitute(title=esc(title), css=css, body=body)


def _case_link(case_id: str, criterion_id: str | None = None) -> str:
    href = f"/cases/{quote(case_id)}" + (f"#{quote(criterion_id)}" if criterion_id else "")
    return f'<a href="{esc(href)}">{esc(criterion_id or case_id)}</a>'


def index_page(run: str, decisions: Mapping[str, Decision], overrides: Sequence[Override],
               about: Mapping[str, str]) -> str:  # fmt: skip
    """The service's front page: how to review, and the run's cases."""
    counts: dict[str, int] = {}
    for o in overrides:
        counts[o.case_id] = counts.get(o.case_id, 0) + 1
    rows = "".join(f"<tr><td>{_case_link(k)}</td><td><span class=\"chip outcome {d.outcome}\">"
                   f"{OUTCOMES[d.outcome][0]}</span></td><td>{esc(_gate_cell(d))}</td>"
                   f"<td>{counts.get(k, 0) or ''}</td></tr>"
                   for k, d in sorted(decisions.items()))  # fmt: skip
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in about.items())
    advisory = bool(decisions) and run_mode(decisions.values()) == ADVISORY
    note, off = (ADVISORY_NOTE, f" {OFF}") if advisory else ("", "")
    legend = (f'<p class="muted"><strong>{GATE}:</strong> the score a case needs before '
              "PolicyLens may approve it on its own, read only when every rule on an approval "
              "path is met. A gate, not a probability: built from the case's structure, never "
              f"from a model's own estimate (structural confidence, D-005).{off}</p>")  # fmt: skip
    body = (f'<main>{NAV}<h1>PolicyLens · review</h1><p class="muted">Lumbar spine MRI prior '
            f"authorization · {len(decisions)} synthetic cases</p>"
            f'<section class="panel banner"><p>{esc(pas.NOTICE)}</p>{note}</section>'
            f'<h2>How to review a case</h2><section class="panel">{HOW_TO}</section>'
            f'<h2>Cases</h2><section class="panel">{legend}<table><tr><th>Case</th>'
            f"<th>Recommendation</th><th>{GATE}</th><th>Overrides</th></tr>"
            f"{rows}</table></section><footer><table>{facts}</table></footer></main>")  # fmt: skip
    return _page("PolicyLens · review", body)


def log_page(run: str, overrides: Sequence[Override], unreadable: Sequence[int] = ()) -> str:
    """The review log: every override on the run, newest first (acceptance criterion 7), and the
    numbers of any lines of the log that couldn't be read, which are skipped."""
    rows = "".join(f"<tr><td>{o.logged_at:%Y-%m-%d %H:%M:%S} UTC</td><td>{_case_link(o.case_id)}"
                   f"</td><td>{_case_link(o.case_id, o.criterion_id)}</td>"
                   f'<td><span class="chip {o.system_status}">{STATUS[o.system_status]}</span></td>'
                   f'<td><span class="chip {o.reviewer_status}">{STATUS[o.reviewer_status]}'
                   f"</span></td><td>{esc(o.reason)}</td></tr>"
                   for o in reversed(overrides))  # fmt: skip
    table = ("<table><tr><th>Logged</th><th>Case</th><th>Rule</th><th>System</th><th>Reviewer"
             f"</th><th>Reason</th></tr>{rows}</table>" if overrides
             else '<p class="muted">No override has been logged on this run yet.</p>')  # fmt: skip
    skipped = (f'<p class="unreadable">{len(unreadable)} lines of the review log couldn\'t be '
               f"read and aren't shown (lines {', '.join(map(str, unreadable))}).</p>"
               if unreadable else "")  # fmt: skip
    body = (f"<main>{NAV}<h1>Review log</h1><p class=\"muted\">Run {esc(run)} · "
            f"{len(overrides)} overrides · as JSON: <a href=\"/overrides\">/overrides</a></p>"
            f'{skipped}<section class="panel">{table}</section><footer><p>{esc(pas.NOTICE)}'
            "</p></footer></main>")  # fmt: skip
    return _page("PolicyLens · review log", body)


def message_page(title: str, text: str, back: str) -> str:
    """A short page for a form that couldn't be logged, with a way back."""
    body = (f'<main>{NAV}<h1>{esc(title)}</h1><section class="panel"><p>{esc(text)}</p>'
            f'<p><a href="{esc(back)}">Back</a></p></section></main>')  # fmt: skip
    return _page(f"PolicyLens · {title}", body)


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
