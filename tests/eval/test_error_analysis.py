"""Cards F2 and F3, field 9: the tagging sheets hold the errors the committed runs make, and two
taggers' sheets compare and settle into counts (scripts/error_analysis.py). Dev files only."""

import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def ea():
    spec = importlib.util.spec_from_file_location("error_analysis",
                                                  ROOT / "scripts/error_analysis.py")  # fmt: skip
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def sheets(ea, tmp_path_factory):
    out = tmp_path_factory.mktemp("tagging")
    made = ea.export(["a", "b"], out)
    return out, made


def _per(key: dict, card: str) -> Counter:
    c = Counter()
    for k in key.values():
        if card == "F2":
            for kind, rows in k.items():
                c.update((row, kind) for row in rows)
        else:
            c.update((k["candidate"], kind) for kind in k["kinds"])
    return c


def test_the_sheets_hold_every_slice_error_and_the_draws(sheets):
    out, made = sheets
    f2 = _per(json.loads((out / "key-F2.json").read_text(encoding="utf-8")), "F2")
    # Slice errors are 35 minus each row's logged catches at its median seed (34, 34, 23, 21).
    assert [f2[(r, "slice error")] for r in ("baseline", "classical", "deep", "foundation")] == [
        1, 1, 12, 14,
    ]  # fmt: skip
    assert all(f2[(r, "wrong ENTAILED, drawn")] == 20
               for r in ("baseline", "classical", "deep", "foundation"))  # fmt: skip
    f3 = _per(json.loads((out / "key-F3.json").read_text(encoding="utf-8")), "F3")
    # D-064's slice misroutes and false approvals; dev-test approves 16, so the holds are all.
    assert [f3[(c, "slice misroute")] for c in ("B0", "classical", "B1", "PolicyLens")] == [
        13, 14, 20, 14,
    ]  # fmt: skip
    assert [f3[(c, "false approval")] for c in ("B0", "classical", "B1", "PolicyLens")] == [
        1, 2, 10, 0,
    ]  # fmt: skip
    assert f3[("PolicyLens", "false hold, drawn")] == 16
    assert made == {"F2": 82, "F3": 105}
    # Both taggers get the same sheet, and F2's doesn't say which rows erred.
    for card in ("F2", "F3"):
        assert (out / f"a-{card}.csv").read_bytes() == (out / f"b-{card}.csv").read_bytes()
    header = (out / "a-F2.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    assert "row" not in header.split(",") and header.endswith("tag,note")


def _fill(path: Path, values: dict[str, list[str]], note: str = "") -> None:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows):
        for column, vs in values.items():
            r[column] = vs[i % len(vs)]
        r["note"] = note
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_two_taggers_compare_settle_and_count(ea, sheets, tmp_path):
    out, _ = sheets
    a, b = tmp_path / "a-F2.csv", tmp_path / "b-F2.csv"
    a.write_bytes((out / "a-F2.csv").read_bytes())
    b.write_bytes((out / "b-F2.csv").read_bytes())
    _fill(a, {"tag": ["SB"]})
    with pytest.raises(ValueError, match="tag 'empty'"):  # b isn't filled yet
        ea.compare("F2", a, b, tmp_path)
    _fill(b, {"tag": ["SB", "NEG"]})
    agreement = ea.compare("F2", a, b, tmp_path)
    assert agreement["tag"]["agree"] == 41 and agreement["tag"]["n"] == 82
    settle = tmp_path / "settle-F2.csv"
    with pytest.raises(ValueError, match="41 items still to settle"):
        ea.report("F2", settle, out / "key-F2.json")
    _fill(settle, {"tag": ["SB"]})
    counts = ea.report("F2", settle, out / "key-F2.json")
    assert counts["deep"]["slice error: SB"] == 12


def test_kappa(ea):
    assert ea.kappa(["SB", "NEG", "SB", "NEG"], ["SB", "NEG", "SB", "NEG"]) == 1.0
    assert ea.kappa(["SB", "SB", "NEG", "NEG"], ["SB", "NEG", "SB", "NEG"]) == 0.0


def test_export_refuses_a_folder_git_would_commit(ea):
    tracked = ROOT / "docs" / "tagging-not-ignored"
    with pytest.raises(ValueError, match="isn't ignored by git"):
        ea.export(["a"], tracked)
    assert not tracked.exists()  # refused before anything was built or written
    ea.check_ignored(ROOT / "coursework" / "slice-tagging")  # ignored: fine
    ea.check_ignored(ROOT.parent / "outside-the-repo")  # outside the repository: fine
