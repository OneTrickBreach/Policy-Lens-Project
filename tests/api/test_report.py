"""A11.1 (from the A8.2 wireframe): the review report shows each rule's clause, both checks
apart, and each quote in place; served, each rule has a live override, and the logged ones are
shown (acceptance criteria 3 and 7)."""

import json
import re
from datetime import UTC, date, datetime

import pytest

from policylens import decide
from policylens.api import overrides as ov
from policylens.api import report
from policylens.criteria import tree
from policylens.decide import thresholds
from policylens.schemas import (
    ConfidenceComponents,
    CriterionResult,
    Decision,
    Document,
    Evidence,
    EvidenceCandidate,
    MissingItem,
    PARequest,
    Provenance,
    RejectedCandidate,
)
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE

TREE = tree.build(SOURCE, POLICY, MANIFEST)[0]  # leaves C2.rf (red flag), C3.care, C4.order
NOTE = Document.build(kind="note", owner_id="case-1-visit", case_id="case-1", source="visit",
                      text="Office visit\nCompleted six weeks of PT <b>with no relief</b> & more.\n"
                           "Denies fever.")  # fmt: skip
ORDER = Document.build(kind="note", owner_id="case-1-order", case_id="case-1", source="order",
                       text="Radiology order\nUnsigned.")  # fmt: skip
CASE = PARequest(case_id="case-1", patient_id="p-1", pool="silver", split="dev",
                 procedure="lumbar_spine_mri", requested_on=date(2026, 10, 1),
                 documents=[NOTE, ORDER], generator={"model": "test"})  # fmt: skip
QUOTE = "Completed six weeks of PT <b>with no relief</b> & more."


def _evidence(cid, start, end, stance="SUPPORTS", ok=True, doc=NOTE):
    span = doc.span(start, end)
    if not ok:  # a span stage 1 couldn't find: same length, another quote
        span = span.model_copy(update={"quote": "x" * (end - start)})
    return Evidence(criterion_id=cid, span=span, stance=stance, span_verified=ok,
                    support_verdict="ENTAILED" if ok else "UNCHECKED",
                    support_score=0.94 if ok else None,
                    verifier="nli-test" if ok else None)  # fmt: skip


def _decision(outcome="INSUFFICIENT_DOCUMENTATION", case_id="case-1", tree_sha=None):
    start = NOTE.text.index(QUOTE)
    care = _evidence("C3.care", start, start + len(QUOTE))
    fever = NOTE.text.index("Denies fever.")
    results = [
        CriterionResult(criterion_id="C2.rf", status="NOT_DOCUMENTED",
                        evidence=[_evidence("C2.rf", fever, fever + 13, "REFUTES", ok=False)]),
        CriterionResult(criterion_id="C3.care", status="MET", evidence=[care], rejected=[
            RejectedCandidate(candidate=EvidenceCandidate(criterion_id="C3.care",
                              document_id="note:other", quote="PT", stance="SUPPORTS"),
                              reason="wrong_case")]),
        CriterionResult(criterion_id="C4.order", status="NOT_DOCUMENTED", evidence=[]),
    ]  # fmt: skip
    return Decision(
        case_id=case_id, outcome=outcome, criterion_results=results, confidence=0.6,
        confidence_components=ConfidenceComponents(typed_fraction=1.0, retrieval_agreement=0.5,
                                                   self_consistency=0.6, all_spans_verified=False,
                                                   min_support_score=0.94),
        missing_documentation=[MissingItem(criterion_id="C4.order",
                                           description="The signed order.")],
        provenance=Provenance(schema_version="1.0.0", tree_version="v0",
                              tree_sha256=tree_sha or decide.tree_sha256(TREE), git_sha="abcdef1",
                              models={"stage2": "nli-test"}, prompt_versions={},
                              created_at=datetime(2026, 11, 1, tzinfo=UTC)),
    )  # fmt: skip


PAGE = report.render(_decision(), CASE, TREE, red_flags=["C2.rf"])


def test_every_rule_shows_its_clause_type_status_and_claim():
    for leaf in TREE.leaves():
        card = re.search(rf'<section class="panel" id="{re.escape(leaf.id)}">(.*?)</section>',
                         PAGE, re.S).group(1)  # fmt: skip
        assert f"<blockquote>{report.esc(leaf.text)}</blockquote>" in card
        assert leaf.type.value.upper() in card and report.esc(leaf.claim) in card
    assert "RED FLAG" in PAGE.split('id="C2.rf"')[1].split("</section>")[0]


def test_the_two_checks_are_shown_apart():
    card = PAGE.split('id="C3.care"')[1].split("</section>")[0]
    assert "<strong>Check 1</strong> · found word for word in this chart: yes" in card
    assert "<strong>Check 2</strong> · does what it claims: yes (0.94, nli-test)" in card
    assert "Counts toward the status." in card
    assert "1 quote(s) dropped at check 1 (wrong_case)." in card


def test_a_quote_is_marked_exactly_where_it_is_in_the_chart():
    marked = re.search(r'<span id="(d0-q0)"></span><mark class="depth-1">(.*?)</mark>', PAGE)
    assert marked.group(2) == report.esc(QUOTE)
    assert f'href="#{marked.group(1)}">show in the chart' in PAGE


def test_each_quote_is_shown_in_its_context():
    card = PAGE.split('id="C3.care"')[1].split("</section>")[0]
    context = card.split('<div class="label">In context</div><div class="doc">')[1]
    assert context.startswith("Office visit\n<mark>" + report.esc(QUOTE) + "</mark>\nDenies")


def test_a_quote_not_at_its_offsets_is_said_so_and_not_marked():
    card = PAGE.split('id="C2.rf"')[1].split("</section>")[0]
    assert "<em>not found at its offsets</em>" in card
    assert "found word for word in this chart: no" in card and "In context" not in card
    assert PAGE.count('<mark class="depth') == 1


def test_a_quote_inside_another_keeps_its_own_place():
    # PT inside the longer quote: both get their own anchor, and the overlap is marked darker.
    inner = NOTE.text.index("six weeks of PT")
    extra = _evidence("C3.care", inner, inner + len("six weeks of PT"))
    d = _decision()
    care = d.criterion_results[1].model_copy(update={"evidence": d.criterion_results[1].evidence
                                                     + [extra]})  # fmt: skip
    d = d.model_copy(update={"criterion_results": [d.criterion_results[0], care,
                                                   d.criterion_results[2]]})  # fmt: skip
    page = report.render(d, CASE, TREE)
    assert '<span id="d0-q1"></span><mark class="depth-2">six weeks of PT</mark>' in page
    assert page.count('href="#d0-q0"') == 1 and page.count('href="#d0-q1"') == 1
    assert "<mark>six weeks of PT</mark>" in page.split('id="C3.care"')[1]


def test_a_quote_on_a_judgment_rule_is_shown_to_the_nurse():
    t = tree.build({**SOURCE, "root": {**SOURCE["root"], "children": [
        {**SOURCE["root"]["children"][0], "children": [
            SOURCE["root"]["children"][0]["children"][0],
            {**SOURCE["root"]["children"][0]["children"][1], "type": "judgment"}]},
        SOURCE["root"]["children"][1]]}}, POLICY, MANIFEST)[0]  # fmt: skip
    page = report.render(_decision(tree_sha=decide.tree_sha256(t)), CASE, t)
    card = page.split('id="C3.care"')[1].split("</section>")[0]
    assert "Shown to the nurse: this rule always needs judgment." in card
    assert "Counts toward the status." not in card


def test_every_branch_shows_its_clause():
    for node in TREE.nodes():
        if node.operator != "LEAF":
            assert (f"<summary>{node.id} <span class=\"muted\">{node.operator}</span></summary>"
                    f'<div class="label">Policy clause · LCD L34220</div>'
                    f"<blockquote>{report.esc(node.text)}</blockquote>") in PAGE  # fmt: skip


def test_chart_text_is_escaped():
    assert "<b>with no relief</b>" not in PAGE
    assert "&lt;b&gt;with no relief&lt;/b&gt; &amp; more." in PAGE


def test_the_outcome_and_the_records_requested():
    assert "Records requested</div>" in PAGE and "The signed order." in PAGE


def test_an_escalation_names_what_holds_it():
    # Here nothing needs judgment and nothing is refuted: the statuses alone don't hold the
    # case, so the page mustn't claim they do.
    held = report.render(_decision(outcome="ESCALATE"), CASE, TREE)
    assert "For a nurse</div><p>A nurse reviews this case and decides.</p>" in held
    assert "needs judgment" not in held.split("</section>")[0].lower()
    d = _decision(outcome="ESCALATE")
    status = {r.criterion_id: "MET" for r in d.criterion_results}
    assert report._why(d, TREE, status) == ""  # every MET quote passed both checks
    # Rule 1's span check: C3 is met, but also cites a quote stage 2 didn't accept. That quote
    # blocks the approval; the page names the rule, and never says the approval rests on it.
    start = NOTE.text.index("Denies fever.")
    near_miss = _evidence("C3.care", start, start + 13).model_copy(
        update={"support_verdict": "NOT_ENTAILED", "support_score": 0.2})  # fmt: skip
    care = d.criterion_results[1].model_copy(
        update={"evidence": d.criterion_results[1].evidence + [near_miss]})  # fmt: skip
    blocked = d.model_copy(update={"criterion_results": [d.criterion_results[0], care,
                                                         d.criterion_results[2]]})  # fmt: skip
    assert report._why(blocked, TREE, status) == (
        "<p>C3.care is met, but also cites a quote the second check didn't accept, so a nurse "
        "decides.</p>")  # fmt: skip
    status = {"C2.rf": "NOT_MET", "C3.care": "NEEDS_JUDGMENT", "C4.order": "MET"}
    assert report._why(d, TREE, status) == (
        "<p>Rules not met or needing judgment: C2.rf (not met), C3.care (needs judgment).</p>"
    )


def _in_mode(d: Decision, mode: str) -> Decision:
    """The decision as made with stage 2 in `mode`, as the pipeline records it."""
    versions = d.provenance.prompt_versions | {"stage2_mode": mode}
    return d.model_copy(update={"provenance": d.provenance.model_copy(
        update={"prompt_versions": versions})})  # fmt: skip


def test_an_advisory_decision_carries_card_f3s_note_and_a_gated_one_doesnt():
    page = report.render(_in_mode(_decision(outcome="ESCALATE"), "advisory"), CASE, TREE)
    banner = page.split('class="panel banner')[1].split("</section>")[0]
    assert "Decision support only: not approved automatically." in banner
    assert "auto-approval is off (D-064)" in banner
    for d in (_in_mode(_decision(outcome="ESCALATE"), "gate"), _decision(outcome="ESCALATE")):
        assert report.NOT_AUTOMATIC not in report.render(d, CASE, TREE)
    # Every rule on an approval path is met: advisory escalated what gating would approve, and
    # the page says so; gated, the same statuses alone don't hold the case.
    d = _decision(outcome="ESCALATE")
    status = {r.criterion_id: "MET" for r in d.criterion_results}
    assert report._why(_in_mode(d, "advisory"), TREE, status) == (
        "<p>Every rule on an approval path is met, but auto-approval is off, so a nurse "
        "decides.</p>")  # fmt: skip
    assert report._why(_in_mode(d, "gate"), TREE, status) == ""


def test_the_index_carries_the_note_only_when_the_whole_run_is_advisory():
    advisory, gate = _in_mode(_decision(), "advisory"), _in_mode(_decision(), "gate")
    assert report.NOT_AUTOMATIC in report.index_page("r", {"case-1": advisory}, [], {})
    assert report.NOT_AUTOMATIC not in report.index_page("r", {"case-1": gate}, [], {})
    assert report.NOT_AUTOMATIC not in report.index_page("r", {"a": advisory, "b": gate}, [], {})
    assert report.run_mode([advisory, advisory]) == "advisory"
    assert report.run_mode([gate]) == "gate"
    assert report.run_mode([advisory, gate]) == "mixed"
    assert report.run_mode([_decision()]) == report.run_mode([]) == "not recorded"


def _banner(confidence: float, **parts) -> str:
    """The decision banner of a page whose decision has this confidence and these parts."""
    d = _decision()
    c = d.confidence_components.model_copy(update=parts)
    page = report.render(d.model_copy(update={"confidence": confidence,
                                              "confidence_components": c}),
                         CASE, TREE, red_flags=["C2.rf"])  # fmt: skip
    return page.split('class="panel banner')[1].split("</section>")[0]


def test_a_zero_confidence_says_why_from_its_own_parts():
    failed = _banner(0.0, all_spans_verified=False)
    assert "It is 0 because check 1 dropped a quote on the decision's path" in failed
    assert "a quote on its path dropped at check 1: yes" in failed
    # The page's C2.rf quote failed check 1 itself, so it doesn't claim every quote passed.
    assert "Every quote shown passed check 1." not in failed
    split = _banner(0.0, all_spans_verified=True, self_consistency=0.0)
    assert ("It is 0 because the extraction samples didn't agree on any rule of its path"
            in split)  # fmt: skip
    both = _banner(0.0, all_spans_verified=True, typed_fraction=0.0, retrieval_agreement=0.0)
    assert "every rule on its path needs a person's judgment and keyword and" in both
    assert "It is 0" not in _banner(0.6) and "It is 0" not in _banner(0.6, self_consistency=0.0)


VERIFIER_V1 = next(iter(thresholds.OPERATING_POINTS))  # its recorded threshold is 0.3161…


def _gated(confidence: float, verifier: str = VERIFIER_V1, mode: str = "gate") -> Decision:
    """The test decision as made in `mode` by `verifier`, at this structural confidence."""
    d = _in_mode(_decision(outcome="ESCALATE"), mode)
    p = d.provenance.model_copy(update={"models": {"stage2": verifier}})
    return d.model_copy(update={"confidence": confidence, "provenance": p})


def _banner_of(d: Decision) -> str:
    return report.render(d, CASE, TREE).split('class="panel banner')[1].split("</section>")[0]


def test_the_gate_is_off_on_an_advisory_decision():
    # A13.2 (D-066): advisory, the score decides nothing, and the page says so.
    banner = _banner_of(_gated(0.46, mode="advisory"))
    assert "<strong>Auto-approval gate: 0.46, off.</strong>" in banner and report.OFF in banner
    assert "clears" not in banner and "below" not in banner
    assert report.gate_state(_gated(0.46, mode="advisory")) == "off"


def test_a_gated_decision_is_set_against_its_verifiers_recorded_threshold():
    tau = thresholds.threshold_for(VERIFIER_V1)
    clears, below = _banner_of(_gated(0.46)), _banner_of(_gated(0.0))
    assert "<strong>Auto-approval gate: 0.46, clears 0.32.</strong>" in clears
    assert "needs at least 0.32, its verifier's recorded threshold" in clears
    assert "<strong>Auto-approval gate: 0.00, below 0.32.</strong>" in below
    assert "below it, a nurse decides." in below and report.OFF not in below
    assert report.gate_state(_gated(tau)) == "clears 0.32"  # rule 5 approves at the threshold
    # A verifier with no recorded threshold: the score alone, compared with nothing.
    none = _gated(0.46, verifier="nli-test")
    assert "<strong>Auto-approval gate: 0.46.</strong>" in _banner_of(none)
    assert report.gate_state(none) == ""


def test_the_gate_keeps_the_structural_confidence_and_its_parts():
    banner = _banner_of(_gated(0.46))
    assert "The score is the structural confidence (D-005)" in banner
    assert ("Typed 1.00, retrieval agreement 0.50, self-consistency 0.60, weakest support among "
            "the quotes the decision relies on 0.94; a quote on its path dropped at check 1: "
            "yes.") in banner  # fmt: skip
    assert "A gate, not a probability" in banner and "all quotes found" not in banner


def test_a_zero_from_check_1_says_the_quotes_shown_passed_when_they_all_did():
    d = _gated(0.0, mode="advisory")
    kept = [r.model_copy(update={"evidence": [e for e in r.evidence if e.span_verified]})
            for r in d.criterion_results]  # fmt: skip
    banner = _banner_of(d.model_copy(update={"criterion_results": kept}))
    assert "It is 0 because check 1 dropped a quote" in banner
    assert "Every quote shown passed check 1." in banner


def test_the_index_shows_the_gate_with_its_state_and_a_short_reason():
    advisory = report.index_page("r", {"a": _gated(0.0, mode="advisory"),
                                       "b": _gated(0.46, mode="advisory")}, [], {})  # fmt: skip
    assert (
        "<th>Auto-approval gate</th>" in advisory and "Structural confidence</th>" not in advisory
    )
    assert "<td>0.00 · off · check 1 dropped a quote</td>" in advisory
    assert "<td>0.46 · off</td>" in advisory
    assert "A gate, not a probability" in advisory and report.OFF in advisory
    gate = report.index_page("r", {"a": _gated(0.0), "b": _gated(0.46)}, [], {})
    assert "<td>0.00 · below 0.32 · check 1 dropped a quote</td>" in gate
    assert "<td>0.46 · clears 0.32</td>" in gate and report.OFF not in gate
    split = _gated(0.0).model_copy(update={"confidence_components": _gated(0.0)
                                           .confidence_components.model_copy(update={
                                               "all_spans_verified": True,
                                               "self_consistency": 0.0})})  # fmt: skip
    assert report._gate_cell(split) == "0.00 · below 0.32 · readings disagree"


def test_quoted_documents_are_shown_and_the_rest_folded():
    assert '<div class="label">1 more documents, not quoted</div>' in PAGE
    assert "<summary>note: Radiology order</summary>" in PAGE


def test_no_denial_wording_and_a_page_on_file_shows_the_override_off():
    # The chart itself may say "Denies fever."; the page's own words never deny (D-001).
    own_words = PAGE.replace(report.esc(NOTE.text), "").replace("Denies fever.", "")
    assert not re.search(r"\bden(y|ied|ial)\b", own_words, re.I)
    assert PAGE.count('class="override" aria-disabled="true"') == len(TREE.leaves())
    assert "<form" not in PAGE and "wireframe" not in PAGE.lower()


def _override(cid="C3.care", status="NOT_DOCUMENTED", reason="Dates <unclear> & short."):
    return ov.make(_decision(), "run-1", cid, status, reason,
                   now=datetime(2026, 11, 20, 9, 30, tzinfo=UTC))  # fmt: skip


def test_a_served_page_has_a_live_override_per_rule_without_its_own_status():
    page = report.render(_decision(), CASE, TREE, red_flags=["C2.rf"], served=True)
    forms = re.findall(r'<form class="override" method="post" action="/cases/case-1/overrides">'
                       r"(.*?)</form>", page, re.S)  # fmt: skip
    assert len(forms) == len(TREE.leaves())
    care = next(x for x in forms if 'value="C3.care"' in x)  # the system found it MET
    assert 'value="MET"' not in care and 'value="NOT_MET"' in care
    assert 'name="reason" required maxlength="1000"' in care
    assert '<a href="/log">Review log</a>' in page


def test_logged_overrides_show_under_their_rule_beside_the_systems_status():
    page = report.render(_decision(), CASE, TREE, overrides=[_override()], served=True)
    card = page.split('id="C3.care"')[1].split("</section>")[0]
    assert "Reviewer: Not documented" in card and "System: Met" in card
    assert "Dates &lt;unclear&gt; &amp; short." in card and "2026-11-20 09:30 UTC" in card
    assert "Reviewer:" not in page.split('id="C2.rf"')[1].split("</section>")[0]


def test_an_override_of_another_case_is_never_shown_on_this_page():
    other = _override().model_copy(update={"case_id": "case-2"})
    with pytest.raises(ValueError, match="an override for case-2"):
        report.render(_decision(), CASE, TREE, overrides=[other])


def test_the_index_and_the_review_log_pages():
    o = _override()
    index = report.index_page("run-1", {"case-1": _decision()}, [o], {"run": "run-1"})
    assert '<a href="/cases/case-1">case-1</a>' in index and "Records requested" in index
    assert "How to review a case" in index and ">1</td></tr>" in index
    log = report.log_page("run-1", [o])
    assert '<a href="/cases/case-1#C3.care">C3.care</a>' in log
    assert "Dates &lt;unclear&gt; &amp; short." in log and "1 overrides" in log
    assert "No override has been logged" in report.log_page("run-1", [])
    for page in (index, log, report.message_page("Override not logged", "x", "/")):
        assert not re.search(r"\bden(y|ied|ial)\b", page, re.I)


def test_the_page_is_deterministic():
    assert report.render(_decision(), CASE, TREE, red_flags=["C2.rf"]) == PAGE


@pytest.mark.parametrize(
    "decision, message",
    [
        (_decision(case_id="case-2"), "for case-2, not case-1"),
        (_decision(tree_sha="0" * 64), "another tree than v0"),
    ],
)
def test_a_decision_for_another_case_or_tree_is_refused(decision, message):
    with pytest.raises(ValueError, match=message):
        report.render(decision, CASE, TREE)


def test_a_quote_from_another_cases_document_is_refused():
    d = _decision()
    other = Document.build(kind="note", owner_id="case-9-x", case_id="case-9", source="x",
                           text=NOTE.text)  # fmt: skip
    ev = _evidence("C3.care", 0, 6, doc=other)
    care = d.criterion_results[1].model_copy(update={"evidence": [ev]})
    d = d.model_copy(update={"criterion_results": [d.criterion_results[0], care,
                                                   d.criterion_results[2]]})  # fmt: skip
    with pytest.raises(ValueError, match="which isn't in case case-1"):
        report.render(d, CASE, TREE)


def test_a_decision_missing_a_rule_is_refused():
    d = _decision()
    d = d.model_copy(update={"criterion_results": d.criterion_results[:2]})
    with pytest.raises(ValueError, match="no result for"):
        report.render(d, CASE, TREE)


def test_the_command_line(tmp_path):
    (tmp_path / "decisions.jsonl").write_text(_decision().model_dump_json() + "\n", "utf-8")
    (tmp_path / "cases.jsonl").write_text(CASE.model_dump_json() + "\n", "utf-8")
    (tmp_path / "tree.json").write_text(TREE.model_dump_json(), "utf-8")
    rf = tmp_path / "rf.json"
    rf.write_text(json.dumps({"tree_version": "v0", "red_flags": ["C2.rf"]}), "utf-8")
    out = tmp_path / "page.html"

    def run(case_id="case-1"):
        return report.main(["--decisions", str(tmp_path / "decisions.jsonl"), "--cases",
                            str(tmp_path / "cases.jsonl"), "--case-id", case_id, "--tree",
                            str(tmp_path / "tree.json"), "--red-flags", str(rf),
                            "--out", str(out)])  # fmt: skip

    assert run() == 0
    assert out.read_text(encoding="utf-8") == PAGE
    with pytest.raises(ValueError, match="case-9 isn't in"):
        run("case-9")
    rf.write_text(json.dumps({"tree_version": "v1", "red_flags": ["C2.rf"]}), "utf-8")
    with pytest.raises(ValueError, match="red flags are for tree v1, not v0"):
        run()
