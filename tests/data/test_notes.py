"""The note generator (B6.3), with a fake LLM client: no call is ever made here.

Covers what docs/specs/note-generator.md promises: no claim text reaches a prompt, quotes
must be verbatim, silence is checked, the planner's counts and eligibility, the template
catalog equals the doc, and holdout cases are never written from here.
"""

import ast
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pytest

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.data.notes import generate as g
from policylens.data.notes import injections as inj
from policylens.data.notes import templates as tpl
from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort
from policylens.schemas import PARequest
from tests.fixtures import pipeline as fx
from tests.fixtures.synthea_bundle import ONSET, bundle, condition, med

NOTES_DIR = config.REPO_ROOT / "policylens" / "data" / "notes"
DOC = config.REPO_ROOT / "docs" / "difficulty-taxonomy.md"


def _assignment(case_id="lbp-0000000001", partition="validation", pool="gold", order=0):
    return splits.Assignment("p1", case_id, "uncomplicated", partition, pool, order)


def _case(visits=11, extra=()):
    res = bundle(visits=visits, extra=[med("n1", m.NSAIDS[1], ONSET + timedelta(days=3), "ep"),
                                       *extra])  # fmt: skip
    return res, cohort.facts(res)


@dataclass
class FakeResponse:
    text: str
    model_served: str = "fake"


class FakeClient:
    """Answers each attempt from a list; records every prompt it is sent."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, messages, **kw):
        assert kw["allow_paid"] is True and kw["max_tokens"] == g.MAX_TOKENS
        self.prompts.append(messages)
        return FakeResponse(self.answers.pop(0))


def _answer(plan, f, *, paraphrase=None, extra_text=""):
    """A well-formed answer: each instruction realized as its own sentence."""
    dates = {"visit": f.requested_on, "prior": f.onset}
    if f.pt_course:
        dates["pt"] = f.pt_course.visits[-1]
    filler = "Routine history and neutral detail follow here as filler text. " * 30
    body = {k: [f"{k.title()} note for low back pain.", filler] for k in plan.notes}
    spans = []
    for it in plan.items:
        if it.note in ("record", "order"):
            continue
        s = f"Planted sentence {it.id} about {it.concept.lower()}."
        body[it.note if it.note in body else "visit"].append(s)
        spans.append({"id": it.id, "note": it.note, "quote": paraphrase if paraphrase and
                      it.id == "P1" else s})  # fmt: skip
    if plan.buried:
        body["visit"] += ["HPI (carried forward from 2025-12-01): same."] * 3
    notes = [{"type": k, "date": str(dates[k]), "text": " ".join(v) + extra_text}
             for k, v in body.items()]  # fmt: skip
    return json.dumps({"notes": notes, "spans": spans})


def _plan(a, res, f, hard=None):
    rec = tpl.record(f, res)
    return inj.plan_case(a, rec, hard or {"hard": [], "near_miss": []},
                         g.red_flag_displays(res, f), g.SEED)  # fmt: skip


# --- what the model sees --------------------------------------------------------------------


def test_no_claim_text_reaches_the_prompt():
    """Experiment card F1, field 12: the generator never sees a criterion's claim."""
    sentinel = "ZZ-CLAIM-SENTINEL"
    claims = [leaf.claim for leaf in fx.TREE.leaves()] + [sentinel]
    res, f = _case()
    client = FakeClient([_answer(_plan(_assignment(), res, f), f)])
    g.generate_case(_assignment(), res, f, {"hard": [], "near_miss": []}, client=client)
    prompt = json.dumps(client.prompts)
    for claim in claims:
        assert claim not in prompt


def test_generator_package_never_reads_the_tree_or_the_policy():
    for path in NOTES_DIR.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any("criteria" in x or "ingest" in x or "verify_cli" in x for x in names), (
            path.name, names)  # fmt: skip
        src = path.read_text(encoding="utf-8")
        for forbidden in ("CRITERIA_DIR", "POLICIES_DIR", "criteria_tree", "CriteriaTree"):
            assert forbidden not in src, (path.name, forbidden)


# --- realizing an answer --------------------------------------------------------------------


def test_good_answer_gives_verbatim_spans_and_a_valid_case():
    res, f = _case()
    a = _assignment()
    plan = _plan(a, res, f)
    gc = g.generate_case(a, res, f, {"hard": [], "near_miss": []},
                         client=FakeClient([_answer(plan, f)]))  # fmt: skip
    case = PARequest.model_validate(gc.case.model_dump())
    docs = {d.document_id: d for d in case.documents}
    for p in gc.record["planted"]:
        assert docs[p["document_id"]].text[p["start_char"] : p["end_char"]] == p["quote"]
    assert gc.record["status"]["CONS"] == "MET"  # 11 visits: 5 weeks
    kinds = {d.source for d in case.documents if d.kind == "note"}
    assert {"pcp_visit", "imaging_order"} <= kinds


def test_paraphrased_quote_is_retried_then_rejected():
    res, f = _case()
    a = _assignment()
    plan = _plan(a, res, f)
    bad = _answer(plan, f, paraphrase="Something the note never says.")
    client = FakeClient([bad, bad, _answer(plan, f)])
    g.generate_case(a, res, f, {"hard": [], "near_miss": []}, client=client)
    assert len(client.prompts) == 3  # two failures, then the good answer
    with pytest.raises(g.GenerationError, match=f"rejected after {g.MAX_ATTEMPTS}"):
        g.generate_case(a, res, f, {"hard": [], "near_miss": []},
                        client=FakeClient([bad] * g.MAX_ATTEMPTS))  # fmt: skip


def test_silent_concept_mentioned_is_rejected():
    res, f = _case()
    a = _assignment()
    hard = {"hard": ["NOT_DOCUMENTED"], "near_miss": [], "not_documented": "EXAM"}
    plan = _plan(a, res, f, hard)
    assert "EXAM" in plan.silent
    leak = _answer(plan, f, extra_text=" Reflexes are symmetric.")
    with pytest.raises(g.GenerationError, match="EXAM planned silent"):
        g.realize(plan, tpl.record(f, res), [], leak, a.case_id)


def test_terse_note_is_rejected():
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    obj = json.loads(_answer(plan, f))
    for n in obj["notes"]:
        n["text"] = (
            " ".join(n["text"].split()[:20])
            + " "
            + " ".join(s["quote"] for s in obj["spans"] if s["note"] == n["type"])
        )
    with pytest.raises(g.GenerationError, match="words"):
        g.realize(plan, tpl.record(f, res), [], json.dumps(obj), "lbp-0000000001")


def test_not_json_is_rejected():
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    with pytest.raises(g.GenerationError, match="JSON"):
        g.realize(plan, tpl.record(f, res), [], "Here are your notes!", "lbp-0000000001")


def test_order_document_variants():
    res, f = _case()
    rec = tpl.record(f, res)
    signed, sig = g.order_document("c1", rec, "signed")
    assert sig in signed.text and str(f.requested_on) in sig
    unsigned, sig = g.order_document("c1", rec, "NM-ORD-01")
    assert re.search(r"signature pending|pending physician signature|not yet signed|awaiting "
                     r"signature", sig, re.I)  # fmt: skip
    undated, sig = g.order_document("c1", rec, "NM-ORD-02")
    assert str(f.requested_on) not in sig and re.search(r"date|undated", sig, re.I)
    assert g.order_document("c1", rec, "NM-ORD-01") == (unsigned, g.order_document(
        "c1", rec, "NM-ORD-01")[1])  # deterministic per case  # fmt: skip
    # The wording varies across cases, so no one string marks the near-miss.
    wordings = {g.order_document(f"c{i}", rec, "NM-ORD-01")[1].replace(str(f.requested_on), "")
                for i in range(40)}  # fmt: skip
    assert len(wordings) >= 3


# --- the plan --------------------------------------------------------------------------------


def _cohort(n, partition, care_visits=11):
    out = []
    for i in range(n):
        res = bundle(visits=care_visits if i % 3 else 0, extra=[
            med(f"n{i}", m.NSAIDS[i % 3], ONSET + timedelta(days=3), "ep")])  # fmt: skip
        res[0] = {**res[0], "id": f"p{i}"}
        f = cohort.facts(res)
        a = splits.Assignment(f"p{i}", f"lbp-{i:010d}", f.branch, partition,
                              "gold" if i < n // 2 else "silver", i)  # fmt: skip
        out.append((a, tpl.record(f, res)))
    return out


@pytest.mark.parametrize("partition", ["train", "validation", "dev-test"])
def test_planner_counts_cap_and_eligibility(partition):
    cases = _cohort(79, partition)  # below FULL_SIZE
    hard = inj.plan_partition(cases, seed=1)
    assert hard == inj.plan_partition(cases, seed=1)  # seeded
    by_id = dict(cases)
    for cid, h in hard.items():
        assert len(h["hard"]) <= inj.MAX_HARD
        for t in h["near_miss"]:
            tm = tpl.BY_ID[t]
            assert tm.partition == partition and tm.requires(by_id[next(
                a for a, _ in cases if a.case_id == cid)])  # fmt: skip
    counts = {k: sum(k in h["hard"] for h in hard.values()) for k in inj.HARD}
    if partition in inj.SLICE_PARTITIONS:
        assert counts["COMPOUND"] == round(0.40 * 79)
    else:
        assert counts["COMPOUND"] == 0  # compound negation exists only in the slice partitions
    for kind in ("NOT_DOCUMENTED",):  # always eligible: exactly its rate
        assert counts[kind] == round(inj.RATES[kind] * 79)


def test_full_size_dev_test_plan_that_misses_a_slice_minimum_is_refused(monkeypatch):
    monkeypatch.setitem(inj.MIN_GOLD_NEAR_MISS_SPANS, "dev-test", 10_000)
    with pytest.raises(inj.PlanError, match="F2"):
        inj.plan_partition(_cohort(80, "dev-test"), seed=1)
    monkeypatch.setitem(inj.MIN_GOLD_NEAR_MISS_SPANS, "dev-test", 0)
    monkeypatch.setitem(inj.MIN_COMPOUND_CASES, "dev-test", 10_000)
    with pytest.raises(inj.PlanError, match="F3"):
        inj.plan_partition(_cohort(80, "dev-test"), seed=1)


def test_red_flag_refuting_near_miss_comes_with_a_screen():
    res, f = _case(extra=[condition("b", m.NOCTURIA, date(2024, 1, 1))])
    f.background["bph_nocturia"] = True
    plan = _plan(_assignment(partition="train"), res, f,
                 {"hard": ["NEAR_MISS"], "near_miss": ["NM-RF-05"]})  # fmt: skip
    assert plan.status["RF"] == "NOT_MET" and "RF" not in plan.silent


# --- templates -------------------------------------------------------------------------------


def test_code_catalog_equals_the_doc_table():
    rows = re.findall(r"^\| `([^`]+)` \| (\w+) \| `([^`]+)` \| [^|]+ \| [^|]+ \| (\w) \| "
                      r"([\w-]+) \| (\w+) \|$", DOC.read_text(encoding="utf-8"), re.M)  # fmt: skip
    doc = {r[0]: r[1:] for r in rows}
    code = {t.id: (t.concept, t.family, t.gold, t.partition, t.status) for t in tpl.CATALOG}
    assert code == doc


def test_predicates_refuse_and_accept():
    res, f = _case(visits=11)
    rec = tpl.record(f, res)
    assert tpl.BY_ID["NM-CONS-03"].requires(rec)  # naproxen course
    assert not tpl.BY_ID["VD-06"].requires(rec)  # needs ibuprofen
    assert not tpl.BY_ID["NM-CONS-01"].requires(rec)  # order is not days after a first visit
    assert not tpl.BY_ID["NM-RF-01"].requires(rec)  # no benign skin lesion in the record
    flagged = cohort.facts(bundle(visits=11, extra=[condition("c", m.CANCER_HISTORY,
                                                              date(2024, 1, 1))]))  # fmt: skip
    rec_flag = tpl.record(flagged, [])
    assert tpl.BY_ID["CMP-01"].requires(rec_flag) and not tpl.BY_ID["CMP-02"].requires(rec_flag)
    assert not tpl.BY_ID["NM-RF-08"].requires(rec_flag)  # personal cancer: no family template


# --- writing cases ---------------------------------------------------------------------------


def test_holdout_is_never_written_from_here(tmp_path):
    with pytest.raises(ValueError, match="holdout"):
        case_io.dev_path("holdout", tmp_path)
    res, f = _case()
    a = splits.Assignment("p1", "lbp-0000000009", "uncomplicated", "holdout", "gold", 0)
    plan = _plan(a, res, f)
    gc = g.generate_case(a, res, f, {"hard": [], "near_miss": []},
                         client=FakeClient([_answer(plan, f)]))  # fmt: skip
    with pytest.raises(ValueError, match="holdout"):
        case_io.write_dev_cases("validation", [gc.case], tmp_path)


def test_dev_cases_round_trip_sorted(tmp_path):
    res, f = _case()
    written = []
    for cid in ("lbp-00000000b2", "lbp-00000000a1"):
        a = _assignment(case_id=cid)
        plan = _plan(a, res, f)
        written.append(g.generate_case(a, res, f, {"hard": [], "near_miss": []},
                                       client=FakeClient([_answer(plan, f)])).case)  # fmt: skip
    path = case_io.write_dev_cases("validation", written, tmp_path)
    back = case_io.read_cases(path)
    assert [c.case_id for c in back] == ["lbp-00000000a1", "lbp-00000000b2"]
    assert Path(path).read_bytes().count(b"\r") == 0


@pytest.mark.parametrize(("extra", "match"), [
    (" Review of Systems: all other systems negative.", "blanket ROS"),
    (" ROS otherwise negative.", "blanket ROS"),
    (" Assessment: chronic low back pain.", "week episode"),
])  # fmt: skip
def test_blanket_ros_and_wrong_chronicity_are_rejected(extra, match):
    res, f = _case()  # onset to request: 60 days, under 12 weeks
    plan = _plan(_assignment(), res, f)
    with pytest.raises(g.GenerationError, match=match):
        g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text=extra),
                  "lbp-0000000001")  # fmt: skip


def test_prompt_states_the_episode_age():
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    prompt = g.build_messages(plan, tpl.record(f, res), [])[1]["content"]
    assert f"episode onset {f.onset}; elapsed time to this visit 8 wk" in prompt


def test_copied_prompt_or_template_wording_is_rejected():
    res, f = _case()
    rec = tpl.record(f, res)
    plan = _plan(_assignment(), res, f)
    copied = _answer(plan, f, extra_text=" Pain began 8 weeks before this visit.")
    with pytest.raises(g.GenerationError, match="copies the prompt"):
        g.realize(plan, rec, [], copied, "lbp-0000000001")
    nm = _plan(_assignment(), res, f, {"hard": ["NEAR_MISS"], "near_miss": ["NM-CONS-03"]})
    pattern = tpl.BY_ID["NM-CONS-03"].pattern
    with pytest.raises(g.GenerationError, match="template's wording"):
        g.realize(nm, rec, [], _answer(nm, f, extra_text=f" Notes: {pattern}."), "lbp-0000000001")
