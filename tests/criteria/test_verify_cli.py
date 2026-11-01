"""The A7.1 sign-off and freeze: every node signed as it stands, coverage, and a frozen hash."""

import copy
import json
import re
from datetime import date

import pytest

from policylens import decide
from policylens.config import CRITERIA_DIR
from policylens.criteria import tree, verify_cli
from policylens.criteria.verify_cli import ND, NJ, NM, fingerprint, node_status
from policylens.schemas import Document
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE

TODAY = date(2026, 11, 1)
FINE = [("care met", {}, "AUTO_APPROVE", [])]  # a scenario the fixture tree passes
SIX_WEEKS = {"C3.care": {"claim": "The patient had six weeks of conservative care."}}


def _walk(src):
    yield src
    for child in src.get("children", []):
        yield from _walk(child)


def _source(changes=None):
    """The fixture list as v1. `changes` maps a node ID to the fields that differ."""
    src = copy.deepcopy(SOURCE) | {"tree_version": "v1"}
    for node in _walk(src["root"]):
        node.update((changes or {}).get(node["id"], {}))
    return src


def _build(src=None, policy=POLICY):
    return tree.build(src or _source(), policy, MANIFEST)


class Script:
    """Answers given in order; input closes after the last one."""

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)


def _sign(t, rf, record, *answers, **kw):
    said, saved = [], []
    ask = Script(*answers)
    verify_cli.sign(t, rf["red_flags"], POLICY, record, today=TODAY, ask=ask, say=said.append,
                    save=lambda r: saved.append(copy.deepcopy(r)), **kw)  # fmt: skip
    return ask, "\n".join(said), saved


def _signed_record(t, rf):
    record = verify_cli.empty_record()
    _sign(t, rf, record, *["y", ""] * len(t.nodes()))
    return record


def _prints(t, rf):
    return [fingerprint(n, rf["red_flags"]) for n in t.nodes()]


# ---- What a sign-off covers --------------------------------------------------------------


@pytest.mark.parametrize(
    "node_id, change",
    [
        ("C3.care", SIX_WEEKS["C3.care"]),
        ("C3.care", {"type": "judgment"}),
        ("C3.care", {"red_flag": True}),
        ("C4.order", {"clause": "An order is required."}),
        ("C1.indication", {"operator": "AND"}),
    ],
)
def test_changing_a_node_voids_only_its_signoff(node_id, change):
    t, rf = _build()
    t2, rf2 = _build(_source({node_id: change}))
    changed = [n.id for n, a, b in zip(t.nodes(), _prints(t, rf), _prints(t2, rf2), strict=True)
               if a != b]  # fmt: skip
    assert changed == [node_id]
    with pytest.raises(ValueError, match=f"not every node is signed off.*{node_id}"):
        verify_cli.freeze(t2, rf2, _signed_record(t, rf), {}, today=TODAY, scenarios=[])


def test_a_new_child_order_changes_the_parents_fingerprint():
    src = _source()
    src["root"]["children"][0]["children"].reverse()  # same nodes, new order under C1
    (t, rf), (t2, _) = _build(), _build(src)
    c1, c1_again = t.node("C1.indication"), t2.node("C1.indication")
    assert fingerprint(c1, rf["red_flags"]) != fingerprint(c1_again, rf["red_flags"])


def test_new_policy_text_voids_every_fingerprint():
    other = Document.build(kind="policy", owner_id="L34220-v40", text=POLICY.text + " ",
                           source=POLICY.source)  # fmt: skip
    (t, rf), (t2, _) = _build(), _build(policy=other)
    assert not set(_prints(t, rf)) & set(_prints(t2, rf))


# ---- The session -------------------------------------------------------------------------


def test_a_full_session_signs_every_node_and_saves_each_answer():
    t, rf = _build()
    record = verify_cli.empty_record()
    answers = [a for n in t.nodes() for a in ("y", f"checked {n.id}")]
    _, said, saved = _sign(t, rf, record, *answers)
    assert len(saved) == len(t.nodes())  # saved after every answer
    assert [s["criterion_id"] for s in record["signoffs"]] == [n.id for n in t.nodes()]
    for s, n in zip(record["signoffs"], t.nodes(), strict=True):
        assert (s["verified_by"], s["verified_on"], s["note"]) == (
            "policy steward", "2026-11-01", f"checked {n.id}")  # fmt: skip
        assert s["node_sha256"] == fingerprint(n, rf["red_flags"])
    assert set(node_status(t, rf["red_flags"], record).values()) == {"signed"}
    assert "Every node is signed off" in said


def test_the_session_shows_the_clause_in_place_and_the_claim():
    t, rf = _build()
    _, said, _ = _sign(t, rf, verify_cli.empty_record(), "s", "s", "s", "s", "q")
    assert "    | Without a red flag, MRI is covered [[after four weeks" in said
    assert "Claim:    The patient had four weeks of conservative care." in said
    assert "Red flag: yes" in said and "Children: C2.rf, C3.care" in said


def test_a_rerun_asks_only_what_isnt_signed():
    t, rf = _build()
    record = verify_cli.empty_record()
    _sign(t, rf, record, "y", "", "y", "", "q")
    _, said, _ = _sign(t, rf, record, "y", "", "y", "", "y", "")
    assert "3 to review" in said and "[1/3] C2.rf" in said and "C0.root: AND" not in said
    assert set(node_status(t, rf["red_flags"], record).values()) == {"signed"}


def test_redo_reviews_every_node_again():
    t, rf = _build()
    _, said, _ = _sign(t, rf, _signed_record(t, rf), "q", redo=True)
    assert "5 to review" in said and "[1/5] C0.root" in said


def test_a_rejection_needs_a_reason_and_leaves_the_node_unsigned():
    t, rf = _build()
    record = verify_cli.empty_record()
    ask, said, _ = _sign(t, rf, record, "maybe", "n", "", "  ", "the clause is too broad", "q")
    assert sum(p.startswith("Sign off?") for p in ask.prompts) == 3  # "maybe" is asked again
    assert sum(p.startswith("What is wrong") for p in ask.prompts) == 3  # so are empty reasons
    assert record["rejected"] == [{
        "criterion_id": "C0.root", "on": "2026-11-01", "reason": "the clause is too broad",
        "node_sha256": fingerprint(t.root, rf["red_flags"]),
    }]  # fmt: skip
    state = node_status(t, rf["red_flags"], record)
    assert state["C0.root"] == "rejected: the clause is too broad"
    assert "edit tree_source.v1.json" in said


def test_signing_a_rejected_node_replaces_the_rejection():
    t, rf = _build()
    record = verify_cli.empty_record()
    _sign(t, rf, record, "n", "unclear", "q")
    _sign(t, rf, record, "y", "fine on a second read", "q")
    assert record["rejected"] == []
    assert [s["criterion_id"] for s in record["signoffs"]] == ["C0.root"]


def test_closing_input_keeps_every_answer_given():
    t, rf = _build()
    _, said, saved = _sign(t, rf, verify_cli.empty_record(), "y", "")  # EOF at the next node
    assert "Stopped. Every answer given so far is saved." in said
    assert [s["criterion_id"] for s in saved[-1]["signoffs"]] == ["C0.root"]


def test_stopping_mid_answer_keeps_the_previous_answer():
    t, rf = _build()
    record = verify_cli.empty_record()
    _sign(t, rf, record, "n", "unclear", "q")
    _, said, _ = _sign(t, rf, record, "y")  # input closes at the note prompt
    assert [r["criterion_id"] for r in record["rejected"]] == ["C0.root"]
    assert "C0.root: rejected: unclear" in said


def test_a_changed_node_comes_back_and_blocks_the_freeze():
    t, rf = _build()
    record = _signed_record(t, rf)
    t2, rf2 = _build(_source(SIX_WEEKS))
    state = node_status(t2, rf2["red_flags"], record)
    assert {i: s for i, s in state.items() if s != "signed"} == {
        "C3.care": "changed since its sign-off"}  # fmt: skip
    with pytest.raises(ValueError, match="not every node is signed off"):
        verify_cli.freeze(t2, rf2, record, {}, today=TODAY, scenarios=FINE)
    _, said, _ = _sign(t2, rf2, record, "y", "")
    assert "1 to review" in said and "Before: changed since its sign-off" in said


def test_signoffs_for_removed_nodes_are_reported_and_ignored():
    t, rf = _build()
    record = _signed_record(t, rf)
    record["signoffs"].append(record["signoffs"][0] | {"criterion_id": "C9.gone"})
    assert verify_cli.stale(t, record) == ["C9.gone"]
    signed, _ = verify_cli.freeze(t, rf, record, {}, today=TODAY, scenarios=FINE)
    assert "C9.gone" not in {s.criterion_id for s in signed.signoffs}


def test_the_record_round_trips_and_is_validated(tmp_path):
    t, rf = _build()
    record = _signed_record(t, rf)
    path = tmp_path / "signoffs.v1.json"
    verify_cli.save_record(record, path)
    assert verify_cli.load_record(path) == record
    record["signoffs"][0]["verified_by"] = ""
    verify_cli.save_record(record, path)
    with pytest.raises(ValueError):
        verify_cli.load_record(path)


def test_the_drafts_shown_are_nemotrons_on_this_policy_only():
    drafts = verify_cli.load_drafts(tree.load_tree().policy_document_id)
    assert [i for i, _ in drafts] == [2]  # samples 0 and 1 were unreadable
    assert verify_cli.load_drafts("policy:L34220-v40:000000000000") == []


def test_the_closest_draft_leaf_is_shown_beside_a_leaf():
    t, rf = _build()
    leaf = t.node("C3.care")
    s = leaf.policy_source
    near = {"id": "D1", "type": "temporal", "claim": "Four weeks.", "start": s.start_char,
            "end": s.end_char}  # fmt: skip
    far = {"id": "D2", "type": "objective", "claim": "Signed.", "start": 0, "end": 5}
    drafts = [(2, [far, near]), (3, [far])]
    shown = verify_cli.show(leaf, "C1.indication", POLICY, rf["red_flags"], drafts)
    assert "Nemotron sample 2: D1 (temporal): Four weeks." in shown
    assert "Nemotron sample 3: no draft leaf shares 50% of this clause" in shown


def test_long_context_lines_are_cut_but_the_clause_is_whole():
    text = "a" * 300 + "\nthe clause line\n" + "b" * 300
    start = text.index("clause")
    shown = verify_cli.context(text, start, start + len("clause"), width=10)
    assert shown.splitlines() == ["    | ..." + "a" * 10, "    | the [[clause]] line",
                                  "    | " + "b" * 10 + "..."]  # fmt: skip


# ---- Coverage ----------------------------------------------------------------------------


def test_approval_paths():
    t, _ = _build()
    assert set(verify_cli.approval_paths(t.root)) == {
        frozenset({"C2.rf", "C4.order"}), frozenset({"C3.care", "C4.order"})}  # fmt: skip


def test_coverage_refuses_leaves_that_share_a_short_name():
    t, rf = _build(_source({"C4.order": {"id": "C2.order"}}))
    assert verify_cli.coverage(t, rf["red_flags"], FINE)[1] == [
        "two leaves share the name before the dot, so the scenarios are ambiguous"]  # fmt: skip


def test_coverage_fails_when_every_path_needs_judgment():
    src = _source({"C2.rf": {"type": "judgment"}, "C3.care": {"type": "unresolvable"}})
    t, rf = _build(src)
    _, problems = verify_cli.coverage(t, rf["red_flags"], [])
    assert problems == ["no approval path is made only of OBJECTIVE and TEMPORAL leaves"]


V0 = tree.load_tree()
V0_FLAGS = json.loads(tree.RED_FLAGS_PATH.read_text(encoding="utf-8"))["red_flags"]


def test_the_committed_v0_passes_every_row():
    lines, problems = verify_cli.coverage(V0, V0_FLAGS)
    assert problems == []
    assert sum(line.startswith("  ok") for line in lines) == len(verify_cli.SCENARIOS)


def test_a_wrong_or_unknown_scenario_is_reported():
    bad = [("wrong", {"C2": NM}, "AUTO_APPROVE", []),
           ("wrong records", {"C2": ND}, verify_cli.INSUFFICIENT, ["C15"]),
           ("unknown", {"C99": ND}, "ESCALATE", [])]  # fmt: skip
    _, problems = verify_cli.coverage(V0, V0_FLAGS, bad)
    assert problems == [
        "wrong: expected AUTO_APPROVE [], got ESCALATE",
        "wrong records: expected INSUFFICIENT_DOCUMENTATION ['C15'], got "
        "INSUFFICIENT_DOCUMENTATION, missing C2",
        "unknown: names leaves the tree doesn't have: ['C99']",
    ]


def _table_rows(md):
    """(leaves that differ, outcome, leaves requested) for each row of draft.md's table."""
    header = "| Scenario | Leaves that differ | Outcome |\n|---|---|---|\n"
    rows = []
    for row in md.split(header, 1)[1].split("\n\n", 1)[0].splitlines():
        _, differ, outcome = (cell.strip() for cell in row.strip("|").split("|", 2))
        changes = {}
        for group in [] if differ == "none" else differ.split("; "):
            ids, status = re.fullmatch(r"(C\d+(?:, C\d+)*) `(\w+)`", group).groups()
            changes |= dict.fromkeys(ids.split(", "), status)
        missing = re.search(r"missing (C\d+(?:, C\d+)*)", outcome)
        rows.append((changes, re.match(r"`(\w+)`", outcome).group(1),
                     missing.group(1).split(", ") if missing else []))  # fmt: skip
    return rows


def test_the_scenarios_are_draft_md_coverage_table():
    # The table is what the steward checked, the code is what runs: they must not drift.
    md = (CRITERIA_DIR / "draft.md").read_text(encoding="utf-8")
    assert _table_rows(md) == [(c, want, m) for _, c, want, m in verify_cli.SCENARIOS]


def test_the_table_test_sees_a_changed_status():
    md = (CRITERIA_DIR / "draft.md").read_text(encoding="utf-8")
    row = "| C15 `NOT_MET` | `ESCALATE` |"
    assert row in md
    changed = _table_rows(md.replace(row, "| C12 `NOT_MET` | `ESCALATE` |"))
    assert changed != [(c, want, m) for _, c, want, m in verify_cli.SCENARIOS]


def test_scenario_statuses_are_real_statuses():
    for _, changes, _, _ in verify_cli.SCENARIOS:
        assert set(changes.values()) <= {"MET", NM, ND, NJ}


# ---- Freezing ----------------------------------------------------------------------------


def test_freeze_attaches_every_signoff_and_records_the_hash():
    t, rf = _build()
    signed, entry = verify_cli.freeze(t, rf, _signed_record(t, rf), {}, today=TODAY,
                                      scenarios=FINE)  # fmt: skip
    assert signed.is_signed_off() and signed.tree_version == "v1"
    assert [s.criterion_id for s in signed.signoffs] == [n.id for n in t.nodes()]
    assert entry == {"tree_sha256": decide.tree_sha256(signed), "red_flags": ["C2.rf"],
                     "policy_document_id": POLICY.document_id,
                     "frozen_on": "2026-11-01"}  # fmt: skip


def test_refreezing_the_same_tree_keeps_its_entry_and_a_change_is_refused():
    t, rf = _build()
    record = _signed_record(t, rf)
    _, entry = verify_cli.freeze(t, rf, record, {}, today=TODAY, scenarios=FINE)
    frozen = {"v1": entry}
    _, again = verify_cli.freeze(t, rf, record, frozen, today=date(2026, 12, 1), scenarios=FINE)
    assert again == entry  # still frozen on the first day
    t2, rf2 = _build(_source(SIX_WEEKS))
    with pytest.raises(ValueError, match="already frozen as .*a change is a new version"):
        verify_cli.freeze(t2, rf2, _signed_record(t2, rf2), frozen, today=TODAY, scenarios=FINE)


def test_a_red_flag_change_alone_is_refused_after_the_freeze():
    # tree_sha256 doesn't cover the red flags, so the frozen record has to.
    t, rf = _build()
    signed, entry = verify_cli.freeze(t, rf, _signed_record(t, rf), {}, today=TODAY,
                                      scenarios=[])  # fmt: skip
    t2, rf2 = _build(_source({"C3.care": {"red_flag": True}}))
    record2 = _signed_record(t2, rf2)
    signed2, _ = verify_cli.freeze(t2, rf2, record2, {}, today=TODAY, scenarios=[])
    assert decide.tree_sha256(signed2) == decide.tree_sha256(signed)
    with pytest.raises(ValueError, match="already frozen"):
        verify_cli.freeze(t2, rf2, record2, {"v1": entry}, today=TODAY, scenarios=[])


def test_freeze_refuses_when_coverage_fails():
    t, rf = _build()
    with pytest.raises(ValueError, match="coverage check fails"):
        verify_cli.freeze(t, rf, _signed_record(t, rf), {}, today=TODAY,
                          scenarios=[("x", {}, "ESCALATE", [])])  # fmt: skip


def _write_frozen(directory, signed, rf, record):
    _, tree_path, rf_path = (directory / p.name for p in tree.paths("v1"))
    for path, text in zip((tree_path, rf_path), tree.dumps(signed, rf), strict=True):
        path.write_text(text, encoding="utf-8", newline="\n")
    verify_cli.save_record(record, directory / "signoffs.v1.json")
    return tree_path, rf_path


def test_check_frozen_catches_any_edit(tmp_path, monkeypatch):
    monkeypatch.setattr(tree, "CRITERIA_DIR", tmp_path)
    t, rf = _build()
    record = _signed_record(t, rf)
    signed, entry = verify_cli.freeze(t, rf, record, {}, today=TODAY, scenarios=FINE)
    frozen = {"v1": entry}
    tree_path, rf_path = _write_frozen(tmp_path, signed, rf, record)
    assert verify_cli.check_frozen(frozen) == []

    assert verify_cli.check_frozen({}) == ["trees not recorded in frozen.json: ['v1']"]

    edited = copy.deepcopy(record)
    edited["signoffs"][2]["note"] = "added after the freeze"
    verify_cli.save_record(edited, tmp_path / "signoffs.v1.json")
    assert verify_cli.check_frozen(frozen) == [
        "signoffs.v1.json isn't the sign-off record of v1"]  # fmt: skip
    (tmp_path / "signoffs.v1.json").unlink()
    assert verify_cli.check_frozen(frozen) == ["v1 can't be read: FileNotFoundError"]
    verify_cli.save_record(record, tmp_path / "signoffs.v1.json")

    text = tree_path.read_text(encoding="utf-8")
    claim = "The patient had four weeks of conservative care."
    tree_path.write_text(text.replace(claim, claim.replace("four", "five")), encoding="utf-8")
    assert verify_cli.check_frozen(frozen) == [  # and the edited node no longer has a sign-off
        "criteria_tree.v1.json isn't the tree frozen as v1",
        "signoffs.v1.json isn't the sign-off record of v1",
    ]
    tree_path.write_text(text.replace("four weeks", "six weeks"), encoding="utf-8")  # bad span
    assert verify_cli.check_frozen(frozen) == ["v1 can't be read: ValidationError"]

    _write_frozen(tmp_path, signed, rf, record)
    rf_path.write_text(json.dumps({"tree_version": "v1", "red_flags": []}), encoding="utf-8")
    assert verify_cli.check_frozen(frozen) == [
        "red_flags.v1.json isn't the red-flag list frozen with v1"]  # fmt: skip

    unsigned = signed.model_copy(update={"signoffs": signed.signoffs[1:]})
    _write_frozen(tmp_path, unsigned, rf, record)
    assert "criteria_tree.v1.json isn't signed off on every node" in verify_cli.check_frozen(frozen)


def test_the_committed_frozen_trees_are_intact():
    # Runs in CI: it needs only the committed files, not the policy text. With nothing frozen
    # it still checks that no tree past v0 was written without being frozen.
    assert verify_cli.check_frozen(verify_cli.load_frozen()) == []


def test_each_frozen_hash_is_written_in_an_adr():
    # frozen.json can be edited together with the tree; an accepted ADR is never edited, so a
    # change to a frozen hash shows in review.
    adrs = " ".join(p.read_text(encoding="utf-8")
                    for p in (CRITERIA_DIR.parent.parent / "docs" / "decisions").iterdir()
                    if p.name.startswith("D-"))  # fmt: skip
    for version, entry in verify_cli.load_frozen().items():
        assert entry["tree_sha256"] in adrs, version


# ---- The command line, end to end on the fixture policy ----------------------------------


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(tree, "CRITERIA_DIR", tmp_path)
    src_path, tree_path, rf_path = (tmp_path / p.name for p in tree.paths("v1"))
    paths = {"SOURCE_PATH": src_path, "TREE_PATH": tree_path, "RED_FLAGS_PATH": rf_path,
             "SIGNOFFS_PATH": tmp_path / "signoffs.v1.json",
             "FROZEN_PATH": tmp_path / "frozen.json"}  # fmt: skip
    for name, value in paths.items():
        monkeypatch.setattr(verify_cli, name, value)
    monkeypatch.setattr(verify_cli, "SCENARIOS", FINE)
    monkeypatch.setattr(verify_cli.parse, "load_policy", lambda: POLICY)
    monkeypatch.setattr(verify_cli.lcd, "load_manifest", lambda: MANIFEST)
    src_path.write_text(json.dumps(_source()), encoding="utf-8")
    return tmp_path


def test_freeze_from_the_command_line(repo, capsys):
    assert verify_cli.main(["freeze"], today=TODAY) == 1
    assert "Not frozen: not every node is signed off" in capsys.readouterr().out
    verify_cli.save_record(_signed_record(*_build()))
    assert verify_cli.main(["coverage"], today=TODAY) == 0
    assert verify_cli.main(["freeze"], today=TODAY) == 0
    v1 = tree.load_tree(repo / "criteria_tree.v1.json")
    frozen = json.loads((repo / "frozen.json").read_text(encoding="utf-8"))
    assert v1.is_signed_off() and frozen["v1"]["tree_sha256"] == decide.tree_sha256(v1)
    assert verify_cli.main(["check"], today=date(2026, 12, 1)) == 0
    capsys.readouterr()

    assert verify_cli.main(["sign"], today=TODAY) == 1  # a frozen version's sign-offs stay
    assert "v1 is frozen" in capsys.readouterr().out

    source = repo / "tree_source.v1.json"
    source.write_text(json.dumps(_source(SIX_WEEKS)), encoding="utf-8")
    assert verify_cli.main(["check"], today=TODAY) == 1  # reported, not a traceback
    assert "FAIL: the source and sign-offs no longer rebuild v1" in capsys.readouterr().out
    source.write_text(json.dumps(_source()), encoding="utf-8")

    path = repo / "criteria_tree.v1.json"
    path.write_text(path.read_text(encoding="utf-8").replace("signed.", "signed!"),
                    encoding="utf-8")  # fmt: skip
    assert verify_cli.main(["check"], today=TODAY) == 1


def test_a_source_with_the_wrong_version_is_refused(repo, capsys):
    (repo / "tree_source.v1.json").write_text(json.dumps(SOURCE), encoding="utf-8")
    assert verify_cli.main(["status"], today=TODAY) == 1
    assert "not 'v1'" in capsys.readouterr().out
