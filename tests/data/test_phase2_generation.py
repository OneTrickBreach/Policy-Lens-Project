"""B7.1 generation changes: the exam-silent prompt (notes-v6), resuming a partition from its
generation records, and the holdout run's guarded paths (D-031). Holdout paths are only ever
tmp_path here, or compared, never opened."""

import json
import re
from datetime import date

import pytest

from policylens import config
from policylens.data import cases as case_io
from policylens.data.notes import generate as g
from policylens.data.notes import injections as inj
from policylens.data.notes import templates as tpl
from policylens.schemas import Document
from tests.data.test_notes import FakeClient, _answer, _assignment, _case, _plan

EXAM_SILENT = {"hard": ["NOT_DOCUMENTED"], "near_miss": [], "not_documented": "EXAM"}


def _prompt(plan, f, res):
    return g.build_messages(plan, tpl.record(f, res), [])[1]["content"]


# --- notes-v6: an exam-silent visit has no Exam section --------------------------------------


def test_exam_silent_prompt_lists_no_exam_section_and_forbids_findings():
    res, f = _case()
    plan = _plan(_assignment(), res, f, EXAM_SILENT)
    assert plan.silent and "EXAM" in plan.silent
    prompt = _prompt(plan, f, res)
    sections = prompt.split("exactly these sections: ", 1)[1].split(".", 1)[0]
    assert "Exam" not in sections and "Assessment and Plan" in sections
    assert "no note has an Exam or Physical Exam section" in prompt
    assert "attendance and exercises only" in prompt


def test_other_prompts_keep_the_exam_section():
    res, f = _case()
    plan = _plan(_assignment(), res, f, {"hard": [], "near_miss": []})
    assert "EXAM" not in plan.silent
    prompt = _prompt(plan, f, res)
    assert "Review of Systems, Exam, Assessment and Plan" in prompt
    assert "documented without an examination" not in prompt


def test_an_exam_heading_is_still_refused_when_the_exam_is_silent():
    res, f = _case()
    plan = _plan(_assignment(), res, f, EXAM_SILENT)
    with pytest.raises(g.GenerationError, match="EXAM planned silent"):
        g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text="\n\nExam: normal."),
                  "lbp-1")  # fmt: skip


def test_the_record_keeps_why_each_attempt_was_rejected():
    res, f = _case()
    a = _assignment()
    hard = {"hard": [], "near_miss": []}
    good = _answer(_plan(a, res, f, hard), f)
    gen = g.generate_case(a, res, f, hard, client=FakeClient(["not json", good]))
    assert len(gen.record["rejected_attempts"]) == 1
    assert "not one JSON object" in gen.record["rejected_attempts"][0]
    assert date.fromisoformat(gen.record["generated_on"])  # silver's labeled_on


# --- resuming a partition --------------------------------------------------------------------


def _with_fake_cases(monkeypatch, seen):
    def fake(a, r, facts, hard, client=None):
        seen.append(a.case_id)
        return type("G", (), {"case": a, "record": {"case_id": a.case_id, "hard": hard["hard"],
                                                    "near_miss": [], "pool": a.pool, "status": {},
                                                    "rejected_attempts": []}})()  # fmt: skip

    monkeypatch.setattr(g, "generate_case", fake)


def test_kept_slots_are_not_generated_again(monkeypatch):
    res, f = _case()
    slots = [(_assignment(case_id=f"lbp-{i:010x}", order=i), res, f) for i in range(4)]
    seen = []
    _with_fake_cases(monkeypatch, seen)
    kept = [{"case_id": slots[0][0].case_id, "hard": [], "near_miss": [], "pool": "gold"}]
    done, records = g.generate_partition(slots, [], 4, kept=kept, log=lambda *_: None)
    assert seen == [x.case_id for x, _, _ in slots[1:]]
    assert [r["case_id"] for r in records] == seen  # only the new ones are returned


def test_a_kept_spare_fills_its_slot_and_is_spent(monkeypatch):
    res, f = _case()
    slots = [(_assignment(case_id=f"lbp-{i:010x}", order=i), res, f) for i in range(2)]
    spares = [(_assignment(case_id=f"lbp-{i:010x}", pool="spare", order=10 + i), res, f)
              for i in (10, 11)]  # fmt: skip
    kept = [{"case_id": spares[0][0].case_id, "replaces": slots[0][0].case_id, "hard": [],
             "near_miss": [], "pool": "gold"}]  # fmt: skip
    seen = []

    def fake(a, r, facts, hard, client=None):
        seen.append(a.case_id)
        raise g.GenerationError("reject")

    monkeypatch.setattr(g, "generate_case", fake)
    with pytest.raises(inj.PlanError, match="no spare left"):
        g.generate_partition(slots, spares, 2, kept=kept, log=lambda *_: None)
    # slot 0 is kept; slot 1 is tried, then the next *unspent* spare, never the kept one
    assert seen == [slots[1][0].case_id, spares[1][0].case_id]


def test_kept_records_from_another_partition_are_refused():
    res, f = _case()
    slots = [(_assignment(case_id="lbp-00000000a1"), res, f)]
    with pytest.raises(inj.PlanError, match="fill no slot"):
        g.generate_partition(slots, [], 1, kept=[{"case_id": "lbp-ffffffffff"}],
                             log=lambda *_: None)  # fmt: skip


def test_the_minimums_count_kept_and_new_cases(monkeypatch):
    res, f = _case()
    slots = [(_assignment(case_id=f"lbp-{i:010x}", order=i), res, f) for i in range(3)]
    _with_fake_cases(monkeypatch, [])
    got = {}
    monkeypatch.setattr(inj, "check_minimums", lambda p, recs: got.setdefault("n", len(recs)))
    kept = [{"case_id": slots[0][0].case_id, "hard": [], "near_miss": [], "pool": "gold"}]
    g.generate_partition(slots, [], 3, kept=kept, log=lambda *_: None)
    assert got["n"] == 3


def test_a_record_without_its_case_stops_the_run():
    with pytest.raises(SystemExit, match="without a case"):
        g.check_kept([{"case_id": "lbp-1"}], {"lbp-2"})
    g.check_kept([{"case_id": "lbp-1"}], {"lbp-1"})


def test_records_merge_by_case_id(tmp_path):
    path = tmp_path / "rec.jsonl"
    g.write_records(path, [{"case_id": "b", "v": 1}, {"case_id": "a", "v": 1}])
    g.write_records(path, [{"case_id": "b", "v": 2}])
    assert g.read_records(path) == [{"case_id": "a", "v": 1}, {"case_id": "b", "v": 2}]
    assert path.read_bytes().count(b"\r") == 0


# --- the holdout run (D-031) -----------------------------------------------------------------


def test_holdout_generation_refuses_to_run_inside_claude_code():
    with pytest.raises(SystemExit, match="outside Claude Code"):
        g.refuse_holdout_in_agent({"CLAUDECODE": "1"})
    g.refuse_holdout_in_agent({})


def test_holdout_records_sit_in_the_guarded_directory_beside_its_cases():
    assert g.record_path("holdout").parent == config.CASES_HOLDOUT_DIR
    assert case_io.holdout_path().parent == config.CASES_HOLDOUT_DIR
    assert g.record_path("validation") == config.MANIFESTS_DIR / "concept" / "validation.jsonl"


def _case_for(partition):
    res, f = _case()
    a = _assignment(partition=partition)
    doc = Document.build(kind="note", owner_id=f"{a.case_id}-note-visit", text="A note.\n",
                         source="pcp_visit", case_id=a.case_id)  # fmt: skip
    return case_io.build_case(a, f, [doc], {"model": "m", "prompt_version": "v",
                                            "seed": "1", "renderer_version": "2"})  # fmt: skip


def test_holdout_cases_are_written_only_as_holdout(tmp_path):
    hold = _case_for("holdout")
    assert hold.split == "holdout"
    path = case_io.write_holdout_cases([hold], root=tmp_path)
    assert path == tmp_path / "holdout.jsonl"
    assert [c.case_id for c in case_io.read_cases(path)] == [hold.case_id]
    with pytest.raises(ValueError, match="is a dev case"):
        case_io.write_holdout_cases([_case_for("validation")], root=tmp_path)
    with pytest.raises(ValueError, match="is a holdout case"):
        case_io.write_dev_cases("validation", [hold], root=tmp_path)
    with pytest.raises(ValueError, match="never written from here"):
        case_io.dev_path("holdout", tmp_path)


def test_a_resumed_run_with_nothing_new_leaves_the_cases_as_they_were(tmp_path):
    kept = _case_for("validation")
    case_io.write_dev_cases("validation", [kept], root=tmp_path)
    before = (tmp_path / "validation.jsonl").read_bytes()
    case_io.write_dev_cases("validation", [], root=tmp_path)
    assert (tmp_path / "validation.jsonl").read_bytes() == before


def test_the_holdout_log_prints_counts_never_ids_statuses_or_text():
    seen = []
    log = g.CountsOnly(3, out=seen.append)
    log("ok lbp-0123456789 gold   hard=['NEAR_MISS'] status={'RF': 'MET'}")
    log("REJECTED lbp-0123456789: the visit note says 'Knee joint inject'")
    log("ok lbp-abcdef0123 silver hard=[] status={'CONS': 'NOT_MET'} (replaces lbp-0123456789)")
    assert seen[-1] == "2/3 new cases, 1 slots refilled by spares"
    assert not any(re.search(r"lbp-|status|hard=|MET|Knee", s) for s in seen)


def test_a_stopped_holdout_run_never_shows_the_rejected_text():
    try:
        try:
            raise g.GenerationError("the visit note says 'Knee joint inject'")
        except g.GenerationError as e:
            raise inj.PlanError("lbp-0123456789 rejected and no spare left") from e
    except inj.PlanError as err:
        msg = g.holdout_stop_message(err)
    assert "no spare left" in msg and "Knee" not in msg
    other = g.holdout_stop_message(g.GenerationError("quote: 'He notes weakness'"))
    assert "weakness" not in other and "GenerationError" in other


def test_hashes_are_repo_relative_sha256(tmp_path):
    f = tmp_path / "x" / "a.jsonl"
    f.parent.mkdir()
    f.write_bytes(b"{}\n")
    assert case_io.hash_files([f], root=tmp_path) == {
        "x/a.jsonl": "ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356"
    }


def test_hash_holdout_covers_the_cases_records_manifests_and_silver_labels(tmp_path):
    hold, silver = tmp_path / "hold", tmp_path / "gold" / "silver_holdout.jsonl"
    gold = tmp_path / "gold" / "holdout.jsonl"  # not sealed yet
    files = case_io.holdout_files(hold, silver, gold)
    assert [p.name for p in files] == ["holdout.jsonl", "generation.jsonl", "manifests.jsonl",
                                       "silver_holdout.jsonl"]  # fmt: skip
    # the real paths come from config, never retyped; the gold labels join once sealed (D-048)
    real = case_io.holdout_files()
    assert real[0] == case_io.holdout_path() and real[3] == config.SILVER_HOLDOUT
    assert real[4:] in ([], [config.GOLD_HOLDOUT])
    out = tmp_path / "hashes.json"
    hold.mkdir()
    for p in files[:3]:
        p.write_text("{}\n")
    with pytest.raises(SystemExit, match="silver_holdout.jsonl"):  # silver not written yet
        case_io.write_holdout_hashes(files, out, root=tmp_path)
    assert not out.exists()
    silver.parent.mkdir()
    silver.write_text("{}\n")
    hashes = case_io.write_holdout_hashes(files, out, root=tmp_path)
    assert sorted(hashes) == ["gold/silver_holdout.jsonl", "hold/generation.jsonl",
                              "hold/holdout.jsonl", "hold/manifests.jsonl"]  # fmt: skip
    assert json.loads(out.read_text()) == {"files": hashes}
    gold.write_text("{}\n")  # sealed: the record covers it too
    assert case_io.holdout_files(hold, silver, gold) == [*files, gold]


def test_hashing_the_holdout_refuses_inside_claude_code(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr("sys.argv", ["cases", "hash-holdout"])
    with pytest.raises(SystemExit, match="own terminal"):
        case_io.main()


@pytest.mark.parametrize(
    ("text", "blanket"),
    [
        ("ROS negative for incontinence.", False),  # NEG-06, a dev-test template
        ("ROS negative for previous attempts at conservative management.", False),
        ("Review of systems is negative for fever and chills.", False),
        ("ROS negative.", True),
        ("ROS is negative otherwise.", True),
        ("All other systems negative.", True),
        ("Review of systems was negative.", True),
        ("Systems reviewed and negative.", True),
    ],
)
def test_a_named_ros_negative_is_not_blanket(text, blanket):
    assert bool(re.search(g.BLANKET_ROS, text, re.I)) is blanket


def test_neg_06_is_plantable_under_the_blanket_check():
    pattern = tpl.BY_ID["NEG-06"].pattern
    assert "ROS negative for" in pattern
    assert not re.search(g.BLANKET_ROS, "ROS negative for saddle anesthesia.", re.I)


@pytest.mark.parametrize("t", sorted(tpl.BY_ID.values(), key=lambda t: t.id), ids=lambda t: t.id)
def test_no_template_trips_a_whole_note_check(t):
    """BLANKET_ROS, COPIED and CHRONIC read the whole note, planted sentences included, so a
    template worded like one of them can never be planted. That killed a dev-test run (NEG-06,
    Oct 30); in a holdout run nobody could see why."""
    for rx in (g.BLANKET_ROS, g.COPIED, g.CHRONIC):
        assert not re.search(rx, t.pattern, re.I), (t.id, rx)
