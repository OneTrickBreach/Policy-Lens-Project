"""Cards F2 and F3, field 9: the error-analysis sheets two people tag, and their comparison.

Dev-test only, never the holdout (D-008). The errors come from committed runs; the tags are
people's. Each tagger fills their own copy without seeing the other's. The sheets hold chart
text, so `export` refuses a folder git doesn't ignore. The settled sheets list, case by case,
where each system went wrong, so they are committed only after the Dec 8 showcase, whose cases
the originator picks blind (specification §7). The counts can go in before.

    uv run python scripts/error_analysis.py export --tagger ishan --tagger deva --out DIR
    uv run python scripts/error_analysis.py compare --card F2 DIR/ishan-F2.csv DIR/deva-F2.csv
    uv run python scripts/error_analysis.py report --card F2 DIR/settle-F2.csv

**Card F2** (stage 2's four rows, on the 40 gold dev-test cases, `2026-11-23-f2-dev-test`), at each
row's median seed by slice catch rate:
- every slice error: a planted near-miss the row judged ENTAILED. Label errors, near-misses the
  settled gold confirms as real support, are left out, as the catch rate leaves them out;
- 20 randomly drawn wrong ENTAILED verdicts among the pipeline spans (all of them, if fewer).
  A verdict the onset-date check made is the code's, not the row's, so it isn't drawn.

One sheet line per span. A span several rows got wrong is tagged once, and `key-F2.json` maps it
back to the rows; the sheet doesn't say which rows erred. Tags: `SB` (Storyboard B's mechanism:
the right concept, but an onset or a duration short of the requirement), `NEG` (negation scope),
`LABEL` (label error: the generator actually wrote real support), `NEW` (say what in the note).

**Card F3** (the four systems on dev-test, gold and silver, each as its one logged run):
- every slice misroute (the 30 compound-negation red-flag cases, D-064);
- every false approval;
- 20 randomly drawn false holds: escalated or records-requested cases whose label outcome is
  approvable.

One sheet line per (candidate, case). Tags: `stage`, where the error starts (`RETRIEVAL`,
`EXTRACTION`, `STAGE2`, `AGGREGATION`, `DATA`); `second_finding`, did the "no" cover a second
finding (`Y`, `N`, `NA`); `reached_nurse`, did the uncertainty signal fire, so the case reached
the nurse (`Y`, `N`, `NA`); `new` (`Y` or `N`; say what in the note).
"""

import argparse
import csv
import importlib.util
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path

from policylens.config import REPO_ROOT
from policylens.eval import metrics
from policylens.eval.derive import resolve
from policylens.eval.runner import refuse_holdout
from policylens.verify import support

RESULTS = REPO_ROOT / "evals" / "results"
F2_RUN = RESULTS / "2026-11-23-f2-dev-test"
PIPELINE_RUN = RESULTS / "2026-11-23-pipeline-dev-test"
F3_RUNS = {  # the ladder's order (card F3, field 10 (b)), as D-064 reads them
    "B0": "2026-12-03-b0-dev-test",
    "classical": "2026-12-03-classical-f3-dev-test",
    "B1": "2026-12-03-b1-dev-test",
    "PolicyLens": "2026-11-23-pipeline-dev-test",
}
DRAWN = 20  # field 9's random draws, per row or candidate
SEED = 20261030  # the project's seed, so the draws are the same on every machine
TAGS = {
    "F2": {"tag": ("SB", "NEG", "LABEL", "NEW")},
    "F3": {"stage": ("RETRIEVAL", "EXTRACTION", "STAGE2", "AGGREGATION", "DATA"),
           "second_finding": ("Y", "N", "NA"), "reached_nurse": ("Y", "N", "NA"),
           "new": ("Y", "N")},
}  # fmt: skip
ENCODING = "utf-8-sig"  # Excel reads the BOM as UTF-8


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _jsonl(path: Path) -> list[dict]:
    text = refuse_holdout(path).read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines() if x.strip()]


def _context(text: str, start: int, end: int) -> str:
    """The quote's sentences, the quote marked with [[ ]]."""
    lo, hi = metrics._sentences_around(text, start, end)
    return (text[lo:start] + "[[" + text[start:end] + "]]" + text[end:hi]).strip()


def _draw(items: Sequence, label: str) -> list:
    """Field 9's random draw: all of them if there are DRAWN or fewer."""
    if len(items) <= DRAWN:
        return list(items)
    return random.Random(f"{SEED}:{label}").sample(sorted(items), DRAWN)


# --- card F2 ----------------------------------------------------------------------------------


def f2_items() -> tuple[list[dict], dict]:
    """The F2 sheet's lines and the key from each line to the rows that erred on it."""
    fc = _script("f2_compare")
    from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV
    from policylens.data import cases as case_io
    from policylens.data.notes import generate as gen
    from policylens.labels import gap, silver
    from policylens.labels.agreement import read_labels
    from policylens.schemas import CriteriaTree, Decision

    tree = CriteriaTree.model_validate_json(
        (CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    cases = [c for c in case_io.read_cases(refuse_holdout(CASES_DEV_DIR / "dev-test.jsonl"))
             if c.pool == "gold"]  # fmt: skip
    ids = {c.case_id for c in cases}
    gold = [g for g in read_labels(refuse_holdout(GOLD_DEV)) if g.case_id in ids]
    decisions = [Decision.model_validate(x) for x in _jsonl(PIPELINE_RUN / "decisions.jsonl")
                 if x["case_id"] in ids]  # fmt: skip
    records = [r for r in gen.read_records(refuse_holdout(gen.record_path("dev-test")))
               if r["case_id"] in ids]  # fmt: skip
    cmap = fc._json(fc.CONCEPT_MAP)
    leaf_map, templates = silver.load_map(cmap, tree), silver.load_templates(cmap)
    manifests, _ = gap.silver_for(records, cases, tree, leaf_map, fc.RECORDS_FALLBACK["dev-test"],
                                  templates)  # fmt: skip
    _, _, slice_rows = fc.pairs(tree, cases, gold, decisions, manifests)
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    claims = {leaf.id: leaf.claim for leaf in tree.leaves()}
    labels = resolve(gold)

    summary = json.loads((F2_RUN / "metrics.json").read_text(encoding="utf-8"))["summary"]
    median = {row: s["median_seed"] for row, s in summary.items()}
    verdicts: dict[str, dict[tuple, dict]] = defaultdict(dict)
    for p in _jsonl(F2_RUN / "pairs.jsonl"):
        if p["seed"] == median[p["row"]]:
            key = (p["case_id"], p["criterion_id"], p["document_id"], p["start_char"],
                   p["end_char"], p["stance"])  # fmt: skip
            verdicts[p["row"]][key] = p

    pipeline = {(d.case_id, e.criterion_id, e.span.document_id, e.span.start_char,
                 e.span.end_char, e.stance): e.span
                for d in decisions for r in d.criterion_results for e in r.evidence
                if e.span_verified}  # fmt: skip

    def confirmed(key: tuple) -> bool:  # as metrics.support_precision confirms a span
        label = labels.get(key[:2])
        golds = [g.span for g in (label.evidence if label else [])
                 if g.support == "ENTAILED" and g.stance == key[5]]  # fmt: skip
        return any(metrics._recovered(g, [pipeline[key]], texts[g.document_id]) for g in golds)

    near = {(r["case_id"], *r["key"]) for r in slice_rows if not r["gold_confirms_support"]}
    erred: dict[tuple, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    for row, mine in verdicts.items():
        for key in near:
            if mine[key]["verdict"] == "ENTAILED":
                erred[key]["slice error"].add(row)
        wrong = [k for k in pipeline if k not in near and mine[k]["verdict"] == "ENTAILED"
                 and mine[k]["verifier"] != support.ONSET_CHECK and not confirmed(k)]  # fmt: skip
        for key in _draw(wrong, f"F2:{row}"):
            erred[key]["wrong ENTAILED, drawn"].add(row)

    items, key_map = [], {}
    for n, key in enumerate(sorted(erred), 1):
        case_id, criterion_id, document_id, start, end, stance = key
        label = labels.get((case_id, criterion_id))
        item = f"F2-{n:03d}"
        items.append({
            "item": item, "case_id": case_id, "criterion": criterion_id,
            "claim": claims[criterion_id], "stance": stance,
            "kind": "planted near-miss" if key in near else "pipeline span",
            "label_status": label.status if label else "",
            "quote_in_context": _context(texts[document_id], start, end),
            "document": document_id,
        })  # fmt: skip
        key_map[item] = {kind: sorted(rows) for kind, rows in erred[key].items()}
    return items, key_map


# --- card F3 ----------------------------------------------------------------------------------


def _evidence(evidence, stage_2: bool) -> str:
    out = []
    for e in evidence:
        verdict = f", stage 2 {e.support_verdict}" if stage_2 and e.span_verified else ""
        checked = "" if e.span_verified else " (rejected at stage 1)"
        out.append(f'{e.stance}{checked}{verdict}: "{e.span.quote}"')
    return " | ".join(out) or "none cited"


def f3_items() -> tuple[list[dict], dict]:
    """The F3 sheet's lines and the key from each line to its candidate and error kinds."""
    f3 = _script("f3_eligibility")
    from policylens.labels.agreement import read_labels
    from policylens.schemas import InjectionManifest

    dev = f3.Dev()
    labels = {}
    for pool, path in f3.LABELS.items():
        mine = [g for g in read_labels(refuse_holdout(path)) if g.case_id in set(dev.ids[pool])]
        labels.update(resolve(mine, unblinded=f3.UNBLINDED))
    planted = defaultdict(list)  # the compound negations planted on a red-flag leaf
    for m in f3._jsonl(f3.MANIFESTS, InjectionManifest):
        for mc in m.criteria:
            for p in mc.planted:
                if mc.criterion_id in dev.flags and (p.template_id or "").startswith("CMP-"):
                    planted[m.case_id].append(f'{mc.criterion_id}: "{p.span.quote}"')
    items, key_map = [], {}
    for candidate, run in F3_RUNS.items():
        ds = f3._decisions(RESULTS / run)
        kinds: dict[str, list[str]] = defaultdict(list)
        holds = []
        for pool, ids in dev.ids.items():
            gold = dev.outcomes[pool]
            for c in ids:
                got = ds[c].outcome
                if c in dev.slice and got != gold[c]:
                    kinds[c].append("slice misroute")
                if got == "AUTO_APPROVE" and gold[c] != "AUTO_APPROVE":
                    kinds[c].append("false approval")
                if got != "AUTO_APPROVE" and gold[c] == "AUTO_APPROVE":
                    holds.append(c)
        for c in _draw(holds, f"F3:{candidate}"):
            kinds[c].append("false hold, drawn")
        stage_2 = candidate == "PolicyLens"  # the only candidate with a stage 2
        for c in sorted(kinds):
            d = ds[c]
            pool = next(p for p, ids in dev.ids.items() if c in ids)
            differs = []
            for r in d.criterion_results:
                label = labels.get((c, r.criterion_id))
                if label is None or label.status == r.status:
                    continue
                theirs = " | ".join(f'{e.stance}: "{e.span.quote}"' for e in label.evidence)
                differs.append(f"{r.criterion_id}: label {label.status} "
                               f"({theirs or 'no evidence'}) / system {r.status} "
                               f"({_evidence(r.evidence, stage_2)})")  # fmt: skip
            item = f"F3-{len(items) + 1:03d}"
            items.append({
                "item": item, "candidate": candidate, "error": "; ".join(kinds[c]),
                "pool": pool, "case_id": c, "label_outcome": dev.outcomes[pool][c],
                "system_outcome": d.outcome,
                "missing_list": "; ".join(m.criterion_id for m in d.missing_documentation),
                "planted_compound_negation": " | ".join(planted.get(c, [])),
                "leaves_that_differ": "\n".join(differs),
            })  # fmt: skip
            key_map[item] = {"candidate": candidate, "kinds": kinds[c]}
    return items, key_map


# --- the sheets -------------------------------------------------------------------------------


def _write(path: Path, rows: Sequence[Mapping], columns: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=ENCODING, newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(columns))
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in columns})


def _read(path: Path) -> list[dict]:
    with Path(path).open(encoding=ENCODING, newline="") as f:
        return list(csv.DictReader(f))


def check_ignored(out: Path) -> None:
    """Refuse an output folder inside the repository that git doesn't ignore, so sheets with
    chart text can't be committed by accident. A folder outside the repository is fine."""
    probe = Path(out).resolve() / "probe.csv"
    try:
        probe.relative_to(REPO_ROOT.resolve())
    except ValueError:
        return  # outside the repository: git can't commit it
    ignored = subprocess.run(["git", "check-ignore", "-q", str(probe)], cwd=REPO_ROOT,
                             capture_output=True).returncode == 0  # fmt: skip
    if not ignored:
        raise ValueError(f"{out} isn't ignored by git; write the sheets under coursework/ "
                         "or another ignored folder")  # fmt: skip


def export(taggers: Sequence[str], out: Path) -> dict[str, int]:
    check_ignored(out)  # before anything is built or written
    made = {}
    for card, build in (("F2", f2_items), ("F3", f3_items)):
        items, key_map = build()
        columns = [*items[0], *TAGS[card], "note"]
        for t in taggers:
            _write(out / f"{t}-{card}.csv", items, columns)
        (out / f"key-{card}.json").write_text(json.dumps(key_map, indent=1) + "\n",
                                              encoding="utf-8", newline="\n")  # fmt: skip
        made[card] = len(items)
    return made


def _check(card: str, rows: Sequence[Mapping], who: str) -> list[str]:
    problems = []
    for r in rows:
        for column, allowed in TAGS[card].items():
            value = (r.get(column) or "").strip().upper()
            if value not in allowed:
                problems.append(f"{who} {r['item']}: {column} {value or 'empty'!r}, "
                                f"not one of {'/'.join(allowed)}")  # fmt: skip
        if card == "F2" and (r.get("tag") or "").strip().upper() == "NEW" and not r.get("note"):
            problems.append(f"{who} {r['item']}: NEW needs a note saying what")
    return problems


def kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa of two taggers on the same items."""
    n = len(a)
    if not n:
        return None
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in ca) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def compare(card: str, sheet_a: Path, sheet_b: Path, out: Path) -> dict:
    """Agreement per tag column, and the settle sheet: agreed tags filled in, the rest blank."""
    a, b = _read(sheet_a), _read(sheet_b)
    who = (Path(sheet_a).stem.split("-")[0], Path(sheet_b).stem.split("-")[0])
    if [r["item"] for r in a] != [r["item"] for r in b]:
        raise ValueError("the two sheets don't hold the same items in the same order")
    problems = _check(card, a, who[0]) + _check(card, b, who[1])
    if problems:
        raise ValueError("fix these first:\n  " + "\n  ".join(problems))
    agreement, rows = {}, []
    for column in TAGS[card]:
        xs = [r[column].strip().upper() for r in a]
        ys = [r[column].strip().upper() for r in b]
        agreement[column] = {"agree": sum(x == y for x, y in zip(xs, ys, strict=True)),
                             "n": len(xs), "kappa": kappa(xs, ys)}  # fmt: skip
    for ra, rb in zip(a, b, strict=True):
        row = {k: v for k, v in ra.items() if k not in TAGS[card] and k != "note"}
        for column in TAGS[card]:
            x, y = ra[column].strip().upper(), rb[column].strip().upper()
            row[f"{column}_{who[0]}"], row[f"{column}_{who[1]}"] = x, y
            row[column] = x if x == y else ""
        row["notes"] = " / ".join(f"{w}: {r['note']}" for w, r in zip(who, (ra, rb), strict=True)
                                  if r.get("note"))  # fmt: skip
        rows.append(row)
    columns = list(rows[0])
    _write(out / f"settle-{card}.csv", rows, columns)
    return agreement


def report(card: str, settled: Path, key: Path) -> dict:
    """Tag counts per row (F2) or candidate (F3), from the settled sheet."""
    rows = _read(settled)
    key_map = json.loads(Path(key).read_text(encoding="utf-8"))
    open_ = [r["item"] for r in rows if any(not r[c].strip() for c in TAGS[card])]
    if open_:
        raise ValueError(f"{len(open_)} items still to settle: {', '.join(open_[:10])}")
    counts: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        k = key_map[r["item"]]
        if card == "F2":
            for kind, who in k.items():
                for row in who:
                    counts[row][f"{kind}: {r['tag'].upper()}"] += 1
        else:
            for column in TAGS[card]:
                counts[k["candidate"]][f"{column}={r[column].upper()}"] += 1
    return {who: dict(sorted(c.items())) for who, c in counts.items()}


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write each tagger's sheets and the keys")
    e.add_argument("--tagger", action="append", required=True)
    e.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compare", help="two taggers' agreement, and the settle sheet")
    c.add_argument("--card", choices=sorted(TAGS), required=True)
    c.add_argument("sheets", nargs=2, type=Path)
    c.add_argument("--out", type=Path)
    r = sub.add_parser("report", help="tag counts per row or candidate, once settled")
    r.add_argument("--card", choices=sorted(TAGS), required=True)
    r.add_argument("settled", type=Path)
    r.add_argument("--key", type=Path)
    a = p.parse_args(argv)
    if a.cmd == "export":
        for card, n in export(a.tagger, a.out).items():
            print(f"{card}: {n} items, one sheet per tagger in {a.out}")
    elif a.cmd == "compare":
        result = compare(a.card, *a.sheets, a.out or a.sheets[0].parent)
        print(json.dumps(result, indent=1))
    else:
        key = a.key or a.settled.parent / f"key-{a.card}.json"
        print(json.dumps(report(a.card, a.settled, key), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
