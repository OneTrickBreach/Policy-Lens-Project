"""The silver audit (B8.1; docs/specs/silver-audit.md): two people check 80 seeded silver train
cases, 20% of all ~400 silver, label by label against the case text (PLAN.md §9.5, item 6).

Two rates, each backing its own claim:
- **The headline: the outcome-change rate.** Each audited case's outcome is derived from silver,
  and again from silver with its WRONG_STATUS corrections (decide.status_outcome). PASS when the
  Wilson upper bound on the share whose outcome changes is within 5% (0 of 80 gives 4.6%).
- **The generator-fix line: the per-label rate,** over 800 labels. Above 5% (Wilson upper; up to
  27 errors pass), the generator is fixed before the Week 9 freeze.
The any-error case rate is reported beside them.

    uv run python -m policylens.labels.audit sample --checkers <h1> <h2> <h3> [--partitions ...]
    uv run python -m policylens.labels.audit export --tree <tree.json>
    uv run python -m policylens.labels.audit import --checker <h> --tree <tree.json> <sheet.csv>...
    uv run python -m policylens.labels.audit settle --tree <tree.json>
    uv run python -m policylens.labels.audit import-settled --tree <tree.json> <settle.csv>
    uv run python -m policylens.labels.audit report --tree <tree.json>

Dev silver only (team decision, Nov 1): auditing holdout silver would mean people reading
holdout text outside the scheduled reads (D-008). The cases come from silver train by default:
dev-test stays unread until every configuration is frozen (experiment cards, Week 9), and
validation's templates are the gold validation cases' too, so reading its silver manifests
would expose them to the gold labelers (as D-033 did). A verdict is an audit record, never a gold
label (D-007), and no model is involved.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from itertools import combinations
from pathlib import Path

from policylens import config, decide
from policylens.data import cases as case_io
from policylens.eval.wilson import wilson
from policylens.labels import sheets
from policylens.labels.agreement import read_labels
from policylens.labels.batches import HANDLE
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

PLAN = config.DATA_DIR / "splits" / "silver_audit.v1.json"
AUDIT_DIR = config.DATA_DIR / "audit"
VERDICTS = AUDIT_DIR / "silver_audit.jsonl"
SETTLED = AUDIT_DIR / "silver_audit_settled.jsonl"
EXPORT_DIR = config.CACHE_DIR / "audit"
PARTITIONS = ("train", "validation", "dev-test")
SAMPLE = 80  # 20% of all ~400 silver; 73 is the least that can bound 0 errors within 5%
SAMPLE_FROM = ("train",)
SEED = "silver-audit-v1"
THRESHOLD = 0.05  # for the outcome-change rate (headline) and the per-label rate (generator)
VERDICT_VALUES = ("OK", "WRONG_STATUS", "WRONG_EVIDENCE", "MISSED_EVIDENCE")
COLUMNS = ("case_id", "criterion_id", "claim", "silver_status", "silver_evidence", "verdict",
           "correct_status", "note")  # fmt: skip
SETTLE_COLUMNS = ("case_id", "criterion_id", "claim", "silver_status", "first", "second",
                  "verdict", "correct_status", "note")  # fmt: skip


class AuditError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def _rank(seed: str, case_id: str) -> str:
    return hashlib.sha256(f"{seed}:{case_id}".encode()).hexdigest()


# --- sample --------------------------------------------------------------------------------


def make_plan(silver: Mapping[str, Sequence[str]], checkers: Sequence[str],
              seed: str = SEED, n: int = SAMPLE,
              partitions: Sequence[str] = SAMPLE_FROM) -> dict:  # fmt: skip
    """`silver` is {partition: silver dev case IDs}. `n` cases from `partitions`, shared in
    proportion to their sizes (largest remainder), each partition ordered by a hash of the case
    ID (not by file order); the cases are dealt to the three pairs of checkers in turn."""
    if len(checkers) != 3 or len(set(checkers)) != 3:
        raise AuditError(["exactly 3 distinct checker handles"])
    if bad := [h for h in checkers if not HANDLE.match(h)]:
        raise AuditError([f"handles are short team handles (a-z, 0-9, -; <= 12): {bad}"])
    if unknown := sorted((set(silver) | set(partitions)) - set(PARTITIONS)):
        raise AuditError([f"dev silver only (D-008): no {unknown}"])
    sizes = {p: len(silver.get(p, ())) for p in partitions}
    if n > sum(sizes.values()):
        raise AuditError([f"{n} cases asked for, but {partitions} hold {sum(sizes.values())}"])
    total = sum(sizes.values())
    quota = {p: n * k // total for p, k in sizes.items()}
    by_remainder = sorted(sizes, key=lambda p: (-(n * sizes[p] % total), partitions.index(p)))
    for p in by_remainder[: n - sum(quota.values())]:
        quota[p] += 1
    drawn = []
    for p in partitions:
        ids = sorted(silver.get(p, ()), key=lambda c: _rank(seed, c))
        drawn += [(p, c) for c in ids[: quota[p]]]
    drawn.sort(key=lambda pc: _rank(seed, pc[1]))
    pairs = list(combinations(checkers, 2))
    return {
        "version": 1,
        "scope": "dev silver only (team decision, Nov 1; D-008)",
        "rule": f"{n} silver cases from {', '.join(partitions)} (20% of all ~400 silver), in "
        "proportion to the partitions' sizes, by a seeded hash of the case ID; dealt to the three "
        "checker pairs in turn",
        "seed": seed,
        "checkers": list(checkers),
        "cases": [
            {"case_id": c, "partition": p, "checkers": list(pairs[i % 3])}
            for i, (p, c) in enumerate(drawn)
        ],  # fmt: skip
    }


def write_plan(plan: dict, path: Path = PLAN, replace: bool = False) -> Path:
    if path.exists() and not replace:
        raise AuditError([f"{path.name} exists and verdicts may point at it; pass --replace"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def assigned(plan: Mapping, checker: str) -> list[str]:
    return [x["case_id"] for x in plan["cases"] if checker in x["checkers"]]


# --- export --------------------------------------------------------------------------------


def _silver_by_case(labels: Sequence[GoldLabel]) -> dict[str, dict[str, GoldLabel]]:
    out: dict[str, dict[str, GoldLabel]] = defaultdict(dict)
    for x in labels:
        if x.annotator.startswith("silver:"):
            out[x.case_id][x.criterion_id] = x
    return out


def evidence_text(label: GoldLabel) -> str:
    return " || ".join(f"{e.stance}/{e.support} {e.span.document_id}@{e.span.start_char}: "
                       f"{e.span.quote}" for e in label.evidence)  # fmt: skip


def audit_sheet(case: PARequest, silver: Mapping[str, GoldLabel], tree: CriteriaTree) -> str:
    """One row per leaf: the claim, silver's status and evidence, and blank verdict columns."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for leaf in tree.leaves():
        x = silver[leaf.id]
        w.writerow([case.case_id, leaf.id, leaf.claim, x.status, evidence_text(x), "", "", ""])
    return buf.getvalue()


def check_sealed(handle: str, seal_hash: str, batch_plan: Mapping, tree: CriteriaTree,
                 sealed_dir: Path) -> None:  # fmt: skip
    """A checker audits only after sealing all their gold labels ("When it runs"): their sealed
    file (`batches seal`) must hash to the one they posted, given whole or as at least its
    first 8 characters, and hold every one of their gold cases, the shared and the singles."""
    from policylens.labels import batches

    path = sealed_dir / f"{handle}.jsonl"
    if not path.exists():
        raise AuditError([f"{handle} has no sealed gold labels here: run batches seal first"])
    text = path.read_text(encoding="utf-8")
    want = seal_hash.strip().lower()
    if len(want) < 8 or not batches.sha256(text).startswith(want):
        raise AuditError([f"{handle}'s sealed file doesn't match the posted hash"])
    mine = [GoldLabel.model_validate_json(x) for x in text.splitlines() if x]
    shared, single = batches.progress(batch_plan, mine, tree, handle)
    need = len(batch_plan["shared"]), len(batch_plan["single"][handle])
    if (shared, single) != need:
        raise AuditError(
            [
                f"{handle} has sealed {shared} of {need[0]} shared and {single} of "
                f"{need[1]} single gold cases: seal them all before auditing"
            ]
        )


def export(plan: Mapping, cases: Sequence[PARequest], labels: Sequence[GoldLabel],
           tree: CriteriaTree, out: Path,
           only: Sequence[str] | None = None) -> dict[str, int]:  # fmt: skip
    """One folder per checker (or only those in `only`): each assigned case's chart and audit
    sheet. Refused before anything is written if a case is missing, isn't dev, or lacks a
    silver label on a leaf."""
    by_id = {c.case_id: c for c in cases}
    silver = _silver_by_case(labels)
    leaves = [leaf.id for leaf in tree.leaves()]
    problems = []
    for x in plan["cases"]:
        c = by_id.get(x["case_id"])
        if c is None:
            problems.append(f"{x['case_id']}: not in the dev case files")
        elif c.split != "dev" or c.pool != "silver":
            problems.append(f"{x['case_id']}: not a silver dev case")
        elif missing := [lf for lf in leaves if lf not in silver.get(c.case_id, {})]:
            problems.append(f"{x['case_id']}: no silver label for {missing}")
    if problems:
        raise AuditError(problems)
    counts = {}
    for h in only if only is not None else plan["checkers"]:
        if h not in plan["checkers"]:
            raise AuditError([f"{h} is not a checker in the plan"])
        d = out / h
        d.mkdir(parents=True, exist_ok=True)
        mine = assigned(plan, h)
        for cid in mine:
            c = by_id[cid]
            (d / f"{cid}.md").write_text(sheets.chart_markdown(c), encoding="utf-8", newline="\n")
            (d / f"{cid}.audit.csv").write_text(audit_sheet(c, silver[cid], tree),
                                                encoding="utf-8", newline="\n")  # fmt: skip
        counts[h] = len(mine)
    return counts


# --- import --------------------------------------------------------------------------------


def _check_row(row: Mapping, silver_status: str, where: str, problems: list[str]) -> None:
    verdict, correct, note = row["verdict"].strip(), row["correct_status"].strip(), row["note"]
    if verdict not in VERDICT_VALUES:
        problems.append(f"{where}: verdict must be one of {VERDICT_VALUES}")
        return
    if verdict == "WRONG_STATUS":
        if correct not in sheets.STATUSES or correct == silver_status:
            problems.append(f"{where}: WRONG_STATUS names a correct status other than silver's")
    elif correct and correct != silver_status:
        problems.append(f"{where}: a correct status differing from silver's is a WRONG_STATUS")
    if verdict != "OK" and not note.strip():
        problems.append(f"{where}: a verdict other than OK needs a note")


def _rows(text: str, columns: Sequence[str], problems: list[str]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.removeprefix("\ufeff")))
    if tuple(reader.fieldnames or ()) != tuple(columns):
        problems.append(f"columns must be {columns}")
        return []
    return list(reader)


def import_sheet(text: str, plan: Mapping, checker: str, labels: Sequence[GoldLabel],
                 tree: CriteriaTree, on: date | None = None) -> list[dict]:  # fmt: skip
    """A checker's filled audit sheet as verdict rows. Every leaf of each case must appear once,
    the case must be the checker's, and silver's status must still be the one exported."""
    problems: list[str] = []
    if checker not in plan["checkers"]:
        raise AuditError([f"{checker} is not a checker in the plan"])
    rows = _rows(text, COLUMNS, problems)
    mine, silver = set(assigned(plan, checker)), _silver_by_case(labels)
    leaves = [leaf.id for leaf in tree.leaves()]
    seen: dict[str, list[str]] = defaultdict(list)
    out = []
    for i, row in enumerate(rows, start=2):
        cid, crit = row["case_id"], row["criterion_id"]
        where = f"line {i} ({cid} {crit})"
        if cid not in mine:
            problems.append(f"{where}: not one of {checker}'s audit cases")
            continue
        if crit not in leaves:
            problems.append(f"{where}: not a leaf of the tree")
            continue
        seen[cid].append(crit)
        current = silver.get(cid, {}).get(crit)
        if current is None or current.status != row["silver_status"]:
            problems.append(f"{where}: silver changed since export; export again")
            continue
        _check_row(row, current.status, where, problems)
        out.append({"case_id": cid, "criterion_id": crit, "checker": checker,
                    "verdict": row["verdict"].strip(),
                    "correct_status": row["correct_status"].strip() or None,
                    "note": row["note"].strip(),
                    "audited_on": (on or date.today()).isoformat()})  # fmt: skip
    for cid, crits in seen.items():
        if sorted(crits) != sorted(leaves):
            problems.append(f"{cid}: every leaf exactly once")
    if problems:
        raise AuditError(problems)
    return out


def merge(path: Path, rows: Sequence[dict], key: tuple[str, ...]) -> Path:
    """Merge rows into a JSONL file by `key`, sorted for stable diffs."""
    existing = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            existing[tuple(r[k] for k in key)] = r
    for r in rows:
        existing[tuple(r[k] for k in key)] = r
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(existing[k], sort_keys=True) + "\n"
                            for k in sorted(existing)), encoding="utf-8", newline="\n")  # fmt: skip
    return path


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


# --- settle and report ---------------------------------------------------------------------


def _pair(v: Mapping) -> tuple[str, str | None]:
    return v["verdict"], v.get("correct_status")


def disagreements(plan: Mapping, verdicts: Sequence[Mapping]) -> list[tuple[str, str]]:
    """(case, criterion) units where both checkers are in and their verdicts differ."""
    by: dict[tuple[str, str], dict[str, Mapping]] = defaultdict(dict)
    for v in verdicts:
        by[(v["case_id"], v["criterion_id"])][v["checker"]] = v
    pairs = {x["case_id"]: x["checkers"] for x in plan["cases"]}
    out = []
    for (cid, crit), vs in sorted(by.items()):
        a, b = pairs[cid]
        if a in vs and b in vs and _pair(vs[a]) != _pair(vs[b]):
            out.append((cid, crit))
    return out


def settle_sheet(plan: Mapping, verdicts: Sequence[Mapping], labels: Sequence[GoldLabel],
                 tree: CriteriaTree) -> str:  # fmt: skip
    """The disputed units, with both checkers' verdicts, for the pair to settle together."""
    claims = {leaf.id: leaf.claim for leaf in tree.leaves()}
    silver = _silver_by_case(labels)
    by = {(v["case_id"], v["criterion_id"], v["checker"]): v for v in verdicts}
    pairs = {x["case_id"]: x["checkers"] for x in plan["cases"]}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(SETTLE_COLUMNS)
    for cid, crit in disagreements(plan, verdicts):
        a, b = (by[(cid, crit, h)] for h in pairs[cid])
        show = [f"{v['checker']}: {v['verdict']} {v.get('correct_status') or ''} "
                f"({v['note']})".replace("  ", " ") for v in (a, b)]  # fmt: skip
        w.writerow([cid, crit, claims[crit], silver[cid][crit].status, *show, "", "", ""])
    return buf.getvalue()


def import_settled(text: str, plan: Mapping, verdicts: Sequence[Mapping],
                   labels: Sequence[GoldLabel], on: date | None = None) -> list[dict]:  # fmt: skip
    """The pair's settled verdicts. Only disputed units may be settled, and each needs a note."""
    problems: list[str] = []
    rows = _rows(text, SETTLE_COLUMNS, problems)
    disputed = set(disagreements(plan, verdicts))
    silver = _silver_by_case(labels)
    pairs = {x["case_id"]: x["checkers"] for x in plan["cases"]}
    out = []
    for i, row in enumerate(rows, start=2):
        unit = (row["case_id"], row["criterion_id"])
        where = f"line {i} ({unit[0]} {unit[1]})"
        if unit not in disputed:
            problems.append(f"{where}: not a disputed unit")
            continue
        _check_row(row, silver[unit[0]][unit[1]].status, where, problems)
        if not row["note"].strip():
            problems.append(f"{where}: a settled verdict needs a note")
        out.append({"case_id": unit[0], "criterion_id": unit[1],
                    "verdict": row["verdict"].strip(),
                    "correct_status": row["correct_status"].strip() or None,
                    "note": row["note"].strip(), "settled_by": list(pairs[unit[0]]),
                    "settled_on": (on or date.today()).isoformat()})  # fmt: skip
    if problems:
        raise AuditError(problems)
    return out


def _kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa over whatever categories appear; None when chance agreement is 1."""
    n = len(a)
    if not n:
        return None
    p_o = sum(x == y for x, y in zip(a, b, strict=True)) / n
    p_e = sum((a.count(s) / n) * (b.count(s) / n) for s in set(a) | set(b))
    return None if abs(1 - p_e) < 1e-12 else round((p_o - p_e) / (1 - p_e), 3)


def _rate(k: int, n: int) -> dict:
    w = wilson(k, n)
    return {"errors": k, "n": n, "rate": w.point, "wilson_low": w.low, "wilson_high": w.high}


def report(plan: Mapping, verdicts: Sequence[Mapping], settled: Sequence[Mapping],
           tree: CriteriaTree, silver: Mapping[str, Mapping[str, str]],
           red_flags: Sequence[str]) -> dict:  # fmt: skip
    """`silver` is {case ID: {leaf: silver status}}. The headline outcome-change rate and its
    pass line; the per-label rate and the generator-fix line; the any-error case rate; the
    per-label rate split by criterion, error type and partition; the checkers' agreement."""
    leaves = [leaf.id for leaf in tree.leaves()]
    by: dict[tuple[str, str], dict[str, Mapping]] = defaultdict(dict)
    for v in verdicts:
        by[(v["case_id"], v["criterion_id"])][v["checker"]] = v
    fixed = {(s["case_id"], s["criterion_id"]): s for s in settled}
    part = {x["case_id"]: x["partition"] for x in plan["cases"]}
    final: dict[tuple[str, str], Mapping] = {}
    missing, pending, first, second = 0, [], [], []
    for x in plan["cases"]:
        a, b = x["checkers"]
        for crit in leaves:
            vs = by.get((x["case_id"], crit), {})
            if a not in vs or b not in vs:
                missing += 1
                continue
            first.append(vs[a]["verdict"])
            second.append(vs[b]["verdict"])
            if _pair(vs[a]) == _pair(vs[b]):
                final[(x["case_id"], crit)] = vs[a]
            elif (x["case_id"], crit) in fixed:
                final[(x["case_id"], crit)] = fixed[(x["case_id"], crit)]
            else:
                pending.append([x["case_id"], crit])
    wrong = {u for u, v in final.items() if v["verdict"] != "OK"}
    total = len(plan["cases"]) * len(leaves)
    by_label = _rate(len(wrong), len(final))
    complete = [x["case_id"] for x in plan["cases"]
                if all((x["case_id"], crit) in final for crit in leaves)]  # fmt: skip
    by_case = _rate(len({u[0] for u in wrong}), len(complete))

    def outcome(statuses: Mapping[str, str]) -> str:
        return decide.status_outcome(tree, dict(statuses), red_flags=red_flags)[0]

    changed = []
    for cid in complete:
        before = dict(silver[cid])
        after = {**before, **{crit: final[(cid, crit)]["correct_status"] for crit in leaves
                              if final[(cid, crit)]["verdict"] == "WRONG_STATUS"}}  # fmt: skip
        if outcome(before) != outcome(after):
            changed.append(cid)
    by_outcome = _rate(len(changed), len(complete))
    if missing or pending:
        line = f"INCOMPLETE: {missing} verdicts missing, {len(pending)} units to settle"
        generator = "INCOMPLETE"
    else:
        hi = by_outcome["wilson_high"]
        line = (f"PASS: outcome-change Wilson upper bound {hi:.3f} <= {THRESHOLD}"
                if hi <= THRESHOLD else
                f"FAIL: outcome-change Wilson upper bound {hi:.3f} > {THRESHOLD}")  # fmt: skip
        hi = by_label["wilson_high"]
        generator = (f"OK: per-label Wilson upper bound {hi:.3f} <= {THRESHOLD}"
                     if hi <= THRESHOLD else
                     f"FIX THE GENERATOR before the Week 9 freeze: per-label Wilson upper "
                     f"bound {hi:.3f} > {THRESHOLD}")  # fmt: skip

    def split(key) -> dict:
        groups: dict[str, list] = defaultdict(list)
        for u in final:
            groups[key(u)].append(u)
        return {g: _rate(len([u for u in us if u in wrong]), len(us))
                for g, us in sorted(groups.items())}  # fmt: skip

    return {
        "scope": plan["scope"],
        "labels_planned": total,
        "line": line,
        "outcome_change_rate": by_outcome,
        "generator_line": generator,
        "label_error_rate": by_label,
        "case_error_rate": by_case,
        "by_criterion": split(lambda u: u[1]),
        "by_partition": split(lambda u: part[u[0]]),
        "by_error_type": dict(sorted(Counter(final[u]["verdict"] for u in wrong).items())),
        "checker_agreement": {
            "units": len(first),
            "raw": round(sum(x == y for x, y in zip(first, second, strict=True)) / len(first), 3)
            if first
            else None,
            "kappa_verdict": _kappa(first, second),
            "kappa_ok_vs_not": _kappa([x == "OK" for x in first], [y == "OK" for y in second]),
        },
        "pending_settle": pending,
        "caveat": "the headline is the outcome-change rate; labels within one case are not "
        "independent, so the per-label rate backs only the generator-fix line",
    }


def summary(r: Mapping) -> str:
    o, e, c = r["outcome_change_rate"], r["label_error_rate"], r["case_error_rate"]
    return (
        f"{r['line']}\noutcome changed: {o['errors']} of {o['n']} cases (Wilson "
        f"{o['wilson_low']:.3f}-{o['wilson_high']:.3f})\ngenerator: {r['generator_line']}; "
        f"labels: {e['errors']} wrong of {e['n']}\ncases with any error: {c['errors']} of "
        f"{c['n']}; checker kappa {r['checker_agreement']['kappa_verdict']}"
    )


# --- command line --------------------------------------------------------------------------


def _dev_silver_cases() -> dict[str, list[PARequest]]:
    out = {}
    for p in PARTITIONS:
        path = case_io.dev_path(p)
        out[p] = (
            [c for c in case_io.read_cases(path) if c.pool == "silver"] if path.exists() else []
        )
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sample")
    p.add_argument("--checkers", nargs="+", required=True)
    p.add_argument(
        "--partitions",
        nargs="+",
        default=list(SAMPLE_FROM),
        help="where the cases come from (default: train; see the module docstring)",
    )
    p.add_argument("--n", type=int, default=SAMPLE)
    p.add_argument("--replace", action="store_true")
    for name in ("export", "import", "settle", "import-settled", "report"):
        s = sub.add_parser(name)
        s.add_argument("--tree", type=Path, required=True)
        if name == "export":
            s.add_argument("--out", type=Path, default=EXPORT_DIR / "round1")
            s.add_argument("--checker", required=True, help="your handle: export only yours")
            s.add_argument(
                "--seal-hash",
                required=True,
                help="the hash you posted when you sealed your gold labels",
            )
        if name == "import":
            s.add_argument("--checker", required=True)
        if name in ("import", "import-settled"):
            s.add_argument("sheets", type=Path, nargs="+")
        if name == "settle":
            s.add_argument("--out", type=Path, default=EXPORT_DIR / "settle.csv")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "sample":
            cases = _dev_silver_cases()
            plan = make_plan({p: [c.case_id for c in cs] for p, cs in cases.items()}, a.checkers,
                             n=a.n, partitions=a.partitions)  # fmt: skip
            print(f"{write_plan(plan, replace=a.replace)}: {len(plan['cases'])} cases")
            return
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
        try:
            flags = sheets.require_frozen(tree)  # D-032
        except ValueError as e:
            raise AuditError([str(e)]) from None
        labels = read_labels(config.SILVER_DEV)
        verdicts = _read(VERDICTS)
        if a.cmd == "export":
            from policylens.labels import batches

            batch_plan = json.loads(batches.PLAN.read_text(encoding="utf-8"))
            check_sealed(a.checker, a.seal_hash, batch_plan, tree, batches.SEALED_DIR)
            cases = [c for cs in _dev_silver_cases().values() for c in cs]
            for h, n in export(plan, cases, labels, tree, a.out, only=[a.checker]).items():
                print(f"{h}: {n} cases in {a.out / h}")
        elif a.cmd == "import":
            rows = [
                r
                for s in a.sheets
                for r in import_sheet(
                    s.read_text(encoding=sheets.SHEET_ENCODING), plan, a.checker, labels, tree
                )
            ]
            print(f"{merge(VERDICTS, rows, ('case_id', 'criterion_id', 'checker'))}: "
                  f"{len(rows)} verdicts")  # fmt: skip
        elif a.cmd == "settle":
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(settle_sheet(plan, verdicts, labels, tree), encoding="utf-8",
                             newline="\n")  # fmt: skip
            print(f"{a.out}: {len(disagreements(plan, verdicts))} units to settle")
        elif a.cmd == "import-settled":
            rows = [
                r
                for s in a.sheets
                for r in import_settled(
                    s.read_text(encoding=sheets.SHEET_ENCODING), plan, verdicts, labels
                )
            ]
            print(f"{merge(SETTLED, rows, ('case_id', 'criterion_id'))}: {len(rows)} settled")
        else:
            silver = defaultdict(dict)
            for x in labels:
                silver[x.case_id][x.criterion_id] = x.status
            r = report(plan, verdicts, _read(SETTLED), tree, silver, flags)
            out = AUDIT_DIR / "silver_audit_report.json"
            out.write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8", newline="\n")
            print(summary(r))
    except AuditError as err:
        raise SystemExit("refused:\n  " + "\n  ".join(err.problems)) from err


if __name__ == "__main__":
    main()
