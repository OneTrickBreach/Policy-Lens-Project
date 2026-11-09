"""Gold settle Part B: span differences, proposed by one labeler, agreed by the other two, and
written as adjudicated labels (B7.2; guide §7; docs/specs/labels-agreement.md).

    uv run python -m policylens.labels.span_settle sheet --proposer <handle> --leaves C2 C6 \
        [--reopen <case_id>:<criterion_id>] --out .cache/labeling/partB.<handle>.csv
    uv run python -m policylens.labels.span_settle import --settled-on <date> <sheet.csv>...

`sheet` lists each pending span difference on the given leaves (and any adjudicated unit named
with --reopen), with every labeler's spans. `import` reads the filled sheets together and writes
one adjudicated label per unit into data/gold/dev.jsonl, or nothing if any row is refused. It
never changes a status, and never picks spans itself: every choice is a person's.
"""

import argparse
import csv
import io
import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from datetime import date
from pathlib import Path

from policylens import config
from policylens.data import cases as case_io
from policylens.labels import agreement as ag
from policylens.labels import sheets
from policylens.labels.silver import DEV_PARTITIONS
from policylens.schemas import CriteriaTree, GoldLabel, LabeledSpan, PARequest
from policylens.verify.span import check_label

LABELERS = ("deva", "teja", "ishan")
TEAM = "team"
FILLED = ("final_spans", "custom_spans", "note")
COLUMNS = ("case_id", "criterion", "status", "kind", "used_now",
           *(f"{h}_spans" for h in LABELERS), *FILLED)  # fmt: skip
# A custom span: a labeler's numbered span ("teja:2"), or a new one by its offsets.
PICK = re.compile(r"^(?P<who>[a-z]+):(?P<n>\d+)$")
NEW = re.compile(r"^(?P<doc>\S+) (?P<start>\d+)-(?P<end>\d+) (?P<stance>SUPPORTS|REFUTES)/"
                 r"(?P<support>ENTAILED|NOT_ENTAILED|CONTRADICTED)$")  # fmt: skip


class SpanSettleError(ValueError):
    def __init__(self, problems: Sequence[str]):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


def _key(e: LabeledSpan) -> tuple:
    return (e.span.document_id, e.span.start_char, e.span.end_char)


def _people(unit: Mapping[str, GoldLabel]) -> dict[str, GoldLabel]:
    return {a: x for a, x in unit.items() if not x.adjudicated}


def _cell(label: GoldLabel | None) -> str:
    if label is None:
        return ""
    return "\n".join(f'[{i}] "{e.span.quote}" | {e.stance}/{e.support} | '
                     f"{e.span.document_id} {e.span.start_char}-{e.span.end_char}"
                     for i, e in enumerate(label.evidence, start=1)) or "(no spans)"  # fmt: skip


def kind(unit: Mapping[str, GoldLabel], status: str) -> str:
    """ "contained" when every agreeing labeler's spans fall within one of theirs."""
    sets = [frozenset(map(_key, x.evidence)) for x in _people(unit).values() if x.status == status]
    big = max(sets, key=len)
    return "contained" if all(s <= big for s in sets) else "differing"


def sheet(labels: Sequence[GoldLabel], leaves: Collection[str], reopen: Collection[tuple] = (),
          unblinded: Collection[str] = ("ishan",)) -> str:  # fmt: skip
    """The fillable sheet: one row per pending span difference on `leaves`, then each
    adjudicated unit in `reopen` (a status already settled, its spans not)."""
    units = ag.units(labels)
    rows = []
    for d in ag.to_settle(labels, unblinded)["span_differences"]:
        if d["criterion_id"].split(".")[0] in leaves:
            unit = units[(d["case_id"], d["criterion_id"])]
            rows.append((d["case_id"], d["criterion_id"], d["status"],
                         kind(unit, d["status"]), d["used"]))  # fmt: skip
    rows.sort(key=lambda r: (r[1], r[3], r[0]))
    for case_id, crit in reopen:
        unit = units.get((case_id, crit), {})
        adj = [x for x in unit.values() if x.adjudicated]
        if not adj:
            raise SpanSettleError([f"{case_id} {crit}: --reopen needs an adjudicated unit"])
        rows.append((case_id, crit, adj[0].status, "adjudicated", TEAM))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(COLUMNS)
    for case_id, crit, status, k, used in rows:
        unit = units[(case_id, crit)]
        w.writerow([case_id, crit, status, k, used,
                    *(_cell(unit.get(h)) for h in LABELERS), "", "", ""])  # fmt: skip
    return buf.getvalue()


def _custom(text: str, unit: Mapping[str, GoldLabel], case: PARequest, where: str,
            problems: list[str]) -> list[LabeledSpan]:  # fmt: skip
    out = []
    for item in filter(None, (x.strip() for x in re.split(r"[,\n]", text))):
        if m := PICK.match(item):
            who, n = m["who"], int(m["n"])
            label = _people(unit).get(who)
            if label is None or not 1 <= n <= len(label.evidence):
                problems.append(f"{where}: {item!r} names no span of {who}'s")
                continue
            out.append(label.evidence[n - 1])
        elif m := NEW.match(item):
            try:
                doc = case.document(m["doc"])
            except KeyError:
                problems.append(f"{where}: no document {m['doc']!r} in case {case.case_id}")
                continue
            s, e = int(m["start"]), int(m["end"])
            if not 0 <= s < e <= len(doc.text):
                problems.append(f"{where}: {s}-{e} lies outside {m['doc']}")
                continue
            out.append(LabeledSpan(span=doc.span(s, e), stance=m["stance"],
                                   support=m["support"]))  # fmt: skip
        else:
            problems.append(f"{where}: {item!r} is neither <labeler>:<n> nor "
                            f"<document_id> <start>-<end> <STANCE>/<SUPPORT>")  # fmt: skip
    if not out and not problems:
        problems.append(f"{where}: custom needs custom_spans")
    return out


def import_sheets(texts: Sequence[str], labels: Sequence[GoldLabel],
                  cases: Mapping[str, PARequest], red_flags: Collection[str], on: date,
                  unblinded: Collection[str] = ("ishan",)) -> list[GoldLabel]:  # fmt: skip
    """One adjudicated label per settled unit, or SpanSettleError listing every problem."""
    units = ag.units(labels)
    pending = {(d["case_id"], d["criterion_id"])
               for d in ag.to_settle(labels, unblinded)["span_differences"]}  # fmt: skip
    problems: list[str] = []
    seen: Counter = Counter()
    out = []
    for t, text in enumerate(texts, start=1):
        reader = csv.DictReader(io.StringIO(text.removeprefix("﻿")))
        if missing := [c for c in ("case_id", "criterion", "status", *FILLED)
                       if c not in (reader.fieldnames or [])]:  # fmt: skip
            problems.append(f"sheet {t}: missing columns {missing}")
            continue
        for i, row in enumerate(reader, start=2):
            unit_id = (row["case_id"].strip(), row["criterion"].strip())
            where = f"sheet {t} line {i} ({unit_id[0]} {unit_id[1]})"
            seen[unit_id] += 1
            unit = units.get(unit_id, {})
            adj = [x for x in unit.values() if x.adjudicated]
            if unit_id not in pending and not adj:
                problems.append(f"{where}: not a pending span difference")
                continue
            status = adj[0].status if adj else next(iter(_people(unit).values())).status
            if row["status"].strip() != status:
                problems.append(f"{where}: the status is {status}; a span settle never changes it")
                continue
            agree = {a: x for a, x in _people(unit).items() if x.status == status}
            choice = row["final_spans"].strip().lower()
            custom = row["custom_spans"].strip()
            if custom and choice != "custom":
                problems.append(f"{where}: custom_spans is filled but final_spans is {choice!r}")
                continue
            if choice == "union":
                evidence = [e for x in agree.values() for e in x.evidence]
            elif choice in agree:
                evidence = list(agree[choice].evidence)
            elif choice in _people(unit):
                problems.append(f"{where}: {choice} labeled it {_people(unit)[choice].status}, "
                                f"not {status}; use custom")  # fmt: skip
                continue
            elif choice == "custom":
                evidence = _custom(custom, unit, cases[unit_id[0]], where, problems)
            else:
                named = ", ".join(sorted(agree))
                problems.append(f"{where}: final_spans must be union, {named} or custom, "
                                f"not {choice!r}")  # fmt: skip
                continue
            by_key: dict[tuple, LabeledSpan] = {}
            for e in evidence:
                if _key(e) in by_key and by_key[_key(e)] != e:
                    problems.append(f"{where}: one span with two stances or supports; use custom")
                by_key.setdefault(_key(e), e)
            evidence = [by_key[k] for k in sorted(by_key)]
            if any(e.support == "CONTRADICTED" for e in evidence):
                problems.append(f"{where}: CONTRADICTED is not used in gold v0 (guide §4)")
                continue
            if rule := sheets._status_rules(status, evidence, unit_id[1] in red_flags):
                problems.append(f"{where}: {rule}")
                continue
            note = row["note"].strip()
            label = GoldLabel(
                case_id=unit_id[0], criterion_id=unit_id[1], status=status, evidence=evidence,
                annotator=TEAM, labeled_on=on, adjudicated=True, adjudicator=TEAM,
                notes=f"Gold settle Part B ({on.isoformat()}): spans settled by deva, teja and "
                      f"ishan (guide §7); {choice}." + (f" {note}" if note else ""),
            )  # fmt: skip
            if reasons := check_label(label, cases[unit_id[0]]):  # stage 1, as sheets import
                problems.append(f"{where}: stage 1 refused a span: {reasons}")
                continue
            out.append(label)
    problems += [f"{c} {k}: on {n} rows" for (c, k), n in sorted(seen.items()) if n > 1]
    if problems:
        raise SpanSettleError(problems)
    return out


def _dev_cases() -> dict[str, PARequest]:
    return {c.case_id: c for p in DEV_PARTITIONS for c in case_io.read_cases(case_io.dev_path(p))}


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, default=config.GOLD_DEV)
    ap.add_argument("--tree", type=Path, default=config.CRITERIA_DIR / "criteria_tree.v1.json")
    ap.add_argument("--unblinded", action="append", default=None, metavar="HANDLE")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sh = sub.add_parser("sheet")
    sh.add_argument("--leaves", nargs="+", required=True, help="e.g. C2 C6 C9")
    sh.add_argument("--reopen", action="append", default=[], metavar="CASE:CRITERION")
    sh.add_argument("--out", type=Path, required=True)
    sh.add_argument("--proposer", required=True, choices=LABELERS)
    im = sub.add_parser("import")
    im.add_argument("sheets", nargs="+", type=Path)
    im.add_argument("--settled-on", type=date.fromisoformat, required=True)
    a = ap.parse_args(argv)
    unblinded = a.unblinded if a.unblinded is not None else ["ishan"]  # D-033
    labels = ag.read_labels(a.labels)
    try:
        if a.cmd == "sheet":
            reopen = [tuple(x.split(":", 1)) for x in a.reopen]
            text = sheet(labels, set(a.leaves), reopen, unblinded)
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(text, encoding=sheets.SHEET_ENCODING, newline="")
            print(f"{a.out}: {text.count(chr(13) + chr(10)) - 1} units for {a.proposer}")
        else:
            tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
            texts = [p.read_text(encoding=sheets.SHEET_ENCODING) for p in a.sheets]
            out = import_sheets(texts, labels, _dev_cases(), sheets.red_flags_for(tree),
                                a.settled_on, unblinded)  # fmt: skip
            sheets.merge(a.labels, out)
            print(f"{a.labels}: {len(out)} adjudicated span labels written")
    except SpanSettleError as e:
        raise SystemExit("refused:\n" + str(e)) from None


if __name__ == "__main__":
    main()
