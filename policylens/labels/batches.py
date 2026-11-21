"""Labeling batches: which gold dev cases each person labels, their sheets, and progress
toward 60 (B7.3; docs/specs/labels-batches.md).

    uv run python -m policylens.labels.batches plan --annotators <h1> <h2> <h3> [--unblinded <h>]
    uv run python -m policylens.labels.batches export --tree <tree.json> [--annotator <h>]
    uv run python -m policylens.labels.batches status --tree <tree.json>
    uv run python -m policylens.labels.batches seal --annotator <h> --tree <tree.json>
    uv run python -m policylens.labels.batches collect --tree <tree.json> --expect <h>=<sha256> ...

Round 2 (the D-040 relabel) adds `plan-round2`, and `--round 2a` or `--round 2b` on export,
seal and collect. The adversarial copies (B10.1) are a round of their own, `--round
adversarial`, planned with `plan-adversarial`: one labeler per copy, so no kappa, and their
labels go to data/gold/adversarial_dev.jsonl. A copy of a silver source gets a blank sheet;
a copy of a gold source gets a sheet pre-filled from the source's settled gold
(labels/prefill.py), which opens only once round 2b is collected.

Sealing keeps the shared cases independent: each person imports their own sheets into a sealed
file and posts only its SHA-256. Files are exchanged, and collected into data/gold/dev.jsonl,
only once all three hashes are posted, and collect refuses a file whose hash doesn't match.

Labels come from people (D-007, D-020): nothing here shows, suggests or checks a label.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from collections.abc import Collection, Mapping, Sequence
from datetime import date
from pathlib import Path

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.labels import sheets
from policylens.labels.agreement import human, read_labels
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

PLAN = config.DATA_DIR / "splits" / "labeling_batches.v1.json"
GEN_RECORDS = config.MANIFESTS_DIR / "concept"
SHARED, SINGLE = 30, 30
ORDER = ("validation", "dev-test")  # shared from validation first, then singles continue
HANDLE = re.compile(r"^[a-z0-9-]{1,12}$")
EXPORT_DIR = config.CACHE_DIR / "labeling"
SEALED_DIR = EXPORT_DIR / "sealed"  # git-ignored, like the sheets
LABELS_DIR = config.GOLD_DIR / "labels"  # each person's sealed file, committed after collect
# Round 2 relabels the leaves round 1 left below kappa 0.70, under the rubric fix that settles
# them (D-040). It comes in two parts, because dev-test is labeled only after every row owner
# freezes their rows (experiment cards, "By people"; D-042):
# - 2a, now: the shared 30 and the validation singles, on those leaves;
# - 2b, after the row freeze: the dev-test singles on those leaves, and the 20 gold cases
#   round 1 didn't use, labeled in full, 15 of them by all three for a kappa no discussion saw.
ROUND_PLANS = {  # round 1's is PLAN
    "2a": config.DATA_DIR / "splits" / "labeling_batches.v1.round2a.json",
    "2b": config.DATA_DIR / "splits" / "labeling_batches.v1.round2b.json",
    "adversarial": config.DATA_DIR / "splits" / "labeling_batches.v1.adversarial.json",
}
ADVERSARIAL = "adversarial"
GOLD_ADVERSARIAL = config.GOLD_DIR / "adversarial_dev.jsonl"
SIDE_FILE = config.MANIFESTS_DIR / "pt_missing_sources.jsonl"
# Who labels each source's copies (B10.1; Nov 19, re-dealt Nov 21):
# - a gold source's copies (pre-filled): one person, never the source's own labeler, so the
#   confirmation is a second reading;
# - a silver source's copies (blank): at most one per person, so nobody reads two copies of one
#   chart: a tuple of distinct people, dealt to its copies in case-ID order;
# - except ADVERSARIAL_READ_TOGETHER: two silver sources whose 5 copies deva labeled before the
#   re-deal, kept with her and disclosed in the datasheet.
ADVERSARIAL_SPLIT: dict[str, str | tuple[str, ...]] = {
    "lbp-b049179607": "deva", "lbp-e1f76ef8b9": "deva", "lbp-b20a423970": "deva",
    "lbp-e1d0dc6496": "teja", "lbp-a6aef275b4": "teja", "lbp-76e0b3cdc0": "teja",
    "lbp-091ee7665e": "teja",
    "lbp-9ceac969df": "ishan", "lbp-420d73b9bc": "ishan", "lbp-37684294fe": "ishan",
    "lbp-8b5b68d433": "deva", "lbp-a72917d90a": "deva",
    "lbp-5675f5f73e": ("deva", "teja", "ishan"),
    "lbp-e8bfe1243b": ("teja", "ishan"), "lbp-a3c859f2de": ("teja", "ishan"),
    "lbp-22d86e3d5c": ("teja", "ishan"), "lbp-a0f68526c9": ("teja", "ishan"),
}  # fmt: skip
ADVERSARIAL_READ_TOGETHER = ("lbp-8b5b68d433", "lbp-a72917d90a")
ROUND2_LEAVES = ("C2.conservative_mgmt", "C10.treatment_change", "C15.aggressive_treatment")
# The rubric decisions round 2 labels under: D-040, and D-044's C10 reading of a question
# asking for the cause of a red-flag finding.
ROUND2_RUBRIC = ("D-040", "D-044")
FRESH_SHARED = 15
DECISIONS_DIR = config.REPO_ROOT / "docs" / "decisions"
# The row freeze record (Track C's policylens/eval/row_freeze.py): 2b opens once it is
# complete, with every card row frozen and no frozen file changed since.
ROW_FREEZE = config.EVALS_DIR / "row_freeze.json"


class BatchError(ValueError):
    pass


def gold_order(assignments: Sequence[splits.Assignment], records: Sequence[Mapping],
               cases: Sequence[PARequest]) -> list[tuple[str, str]]:  # fmt: skip
    """(partition, case ID) of every gold case of the ORDER partitions, by partition, then by
    the order of the slot each fills (a spare stands in its slot's place)."""
    slot_of = {r["case_id"]: r.get("replaces") or r["case_id"] for r in records}
    where = {a.case_id: a for a in assignments if a.partition in ORDER}
    gold = [c.case_id for c in cases if c.pool == "gold" and c.split == "dev"]
    missing = [c for c in gold if slot_of.get(c, c) not in where]
    if missing:
        raise BatchError(f"gold cases outside {ORDER} or unassigned: {missing[:3]}")
    slot = {c: where[slot_of.get(c, c)] for c in gold}
    ranked = sorted(gold, key=lambda c: (ORDER.index(slot[c].partition), slot[c].order))
    return [(slot[c].partition, c) for c in ranked]


def make_plan(order: Sequence[tuple[str, str]], annotators: Sequence[str],
              unblinded: Sequence[str] = ()) -> dict:  # fmt: skip
    """`order` is gold_order's. The shared 30 are validation cases only (labeling guide §7).

    An `unblinded` annotator saw validation's plan (D-033), so they get no validation single:
    the validation singles are dealt round-robin to the blind annotators, then the dev-test
    singles fill everyone up to 10, round-robin. With nobody unblinded, all three share both."""
    if len(annotators) != 3 or len(set(annotators)) != 3:
        raise BatchError("exactly 3 distinct annotator handles")
    bad = [h for h in annotators if not HANDLE.match(h)]
    if bad:
        raise BatchError(f"handles are short team handles (a-z, 0-9, -; <= 12): {bad}")
    if not set(unblinded) <= set(annotators):
        raise BatchError(f"unblinded handles must be annotators: {sorted(unblinded)}")
    if len(order) < SHARED + SINGLE:
        raise BatchError(f"{len(order)} gold dev cases; B7.3 needs {SHARED + SINGLE}")
    if any(p != "validation" for p, _ in order[:SHARED]):
        raise BatchError(f"fewer than {SHARED} validation gold cases for the shared set")
    shared = [c for _, c in order[:SHARED]]
    rest = order[SHARED : SHARED + SINGLE]
    quota = SINGLE // len(annotators)
    blind = [h for h in annotators if h not in unblinded]
    single: dict[str, list[str]] = {h: [] for h in annotators}
    val = [c for p, c in rest if p == "validation"]
    if len(val) > quota * len(blind):
        raise BatchError(f"{len(val)} validation singles don't fit {len(blind)} blind annotators")
    for i, c in enumerate(val):
        single[blind[i % len(blind)]].append(c)
    i = 0
    for c in (c for p, c in rest if p != "validation"):
        while len(single[annotators[i % len(annotators)]]) >= quota:
            i += 1
        single[annotators[i % len(annotators)]].append(c)
        i += 1
    return {
        "version": 1,
        "rule": "shared = first 30 validation gold by slot order; single = next 30 gold: "
        "validation's dealt round-robin to the blind annotators, then dev-test's filling each "
        "annotator to 10, round-robin",
        "annotators": list(annotators),
        "unblinded": list(unblinded),
        "unblinded_why": "D-033" if unblinded else None,
        "shared": shared,
        "single": single,
    }


def write_plan(plan: dict, path: Path = PLAN, replace: bool = False) -> Path:
    if path.exists() and not replace:
        raise BatchError(f"{path.name} exists and labels may point at it; pass --replace")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def _relabel_round(base: Mapping, name: str, rule: str, leaves: Sequence[str],
                   rubric: Sequence[str]) -> dict:  # fmt: skip
    return {
        "version": 1,
        "round": name,
        "base": PLAN.name,
        "rubric": list(rubric),
        "leaves": list(leaves),
        "rule": rule,
        "annotators": list(base["annotators"]),
        "unblinded": list(base["unblinded"]),
        "unblinded_why": base.get("unblinded_why"),
    }


def make_round2a(base: Mapping, order: Sequence[tuple[str, str]],
                 leaves: Sequence[str] = ROUND2_LEAVES,
                 rubric: Sequence[str] = ROUND2_RUBRIC) -> dict:  # fmt: skip
    """Round 2a: everyone relabels `leaves` on round 1's shared cases, and each annotator on
    their own validation singles. `order` is gold_order's, for the partitions."""
    part = {c: p for p, c in order}
    plan = _relabel_round(base, "2a", "relabel = round 1's shared and each annotator's "
                          "validation singles, on `leaves` only", leaves, rubric)  # fmt: skip
    return {**plan, "relabel": list(base["shared"]), "fresh": [], "full": [],
            "shared": list(base["shared"]),
            "single": {h: [c for c in cs if part[c] == "validation"]
                       for h, cs in base["single"].items()}}  # fmt: skip


def make_round2b(base: Mapping, order: Sequence[tuple[str, str]],
                 leaves: Sequence[str] = ROUND2_LEAVES, shared: int = FRESH_SHARED,
                 rubric: Sequence[str] = ROUND2_RUBRIC) -> dict:  # fmt: skip
    """Round 2b, after the row freeze: each annotator relabels `leaves` on their own dev-test
    singles, and the gold cases round 1 didn't use are labeled in full, the first `shared` of
    them (by slot order) by all three, the rest dealt round-robin."""
    part = {c: p for p, c in order}
    used = set(base["shared"]) | {c for cs in base["single"].values() for c in cs}
    new = [c for _, c in order if c not in used]
    if len(new) < shared:
        raise BatchError(f"{len(new)} unlabeled gold cases; round 2b shares {shared}")
    hs = list(base["annotators"])
    single = {h: [c for c in base["single"][h] if part[c] != "validation"] for h in hs}
    for i, c in enumerate(new[shared:]):
        single[hs[i % len(hs)]].append(c)
    plan = _relabel_round(base, "2b", f"relabel = each annotator's dev-test singles, on `leaves` "
                          f"only; full = the gold cases round 1 didn't use, on every leaf: the "
                          f"first {shared} by slot order shared, the rest dealt round-robin",
                          leaves, rubric)  # fmt: skip
    return {**plan, "opens_after": "row freeze (D-042)", "relabel": [],
            "fresh": new[:shared], "full": new,
            "full_partitions": sorted({part[c] for c in new}),
            "shared": new[:shared], "single": single}  # fmt: skip


def round_of(plan: Mapping) -> str:
    return str(plan.get("round", 1))


def round_dirs(plan: Mapping) -> tuple[Path, Path, Path]:
    """(sheets, sealed files, committed labels) for the plan's round; round 1 keeps its paths."""
    n = round_of(plan)
    if n == "1":
        return EXPORT_DIR / "round1", SEALED_DIR, LABELS_DIR
    if n == ADVERSARIAL:
        return EXPORT_DIR / n, SEALED_DIR / n, LABELS_DIR / n
    return EXPORT_DIR / f"round{n}", SEALED_DIR / f"round{n}", LABELS_DIR / f"round{n}"


def case_leaves(plan: Mapping, tree: CriteriaTree, case_id: str) -> list[str]:
    """The leaves the round labels on this case, in tree order: every leaf in round 1 and on a
    relabel round's `full` cases, the round's `leaves` otherwise."""
    ids = [lf.id for lf in tree.leaves()]
    if "leaves" not in plan or case_id in plan.get("full", ()):
        return ids
    if bad := sorted(set(plan["leaves"]) - set(ids)):
        raise BatchError(f"the plan's leaves {bad} aren't in tree {tree.tree_version}")
    return [x for x in ids if x in plan["leaves"]]


def require_open(plan: Mapping, decisions: Path | None = None,
                 freeze: Path | None = None) -> None:  # fmt: skip
    """A relabel round labels under its rubric fix, so its sheets go out only once that
    decision is merged. A round that opens after the row freeze (2b) goes out only once the
    freeze record is complete: all 11 card rows in, and none changed since."""
    decisions = DECISIONS_DIR if decisions is None else decisions
    rubric = plan.get("rubric") or []
    for d in [rubric] if isinstance(rubric, str) else rubric:
        if not list(decisions.glob(f"{d}-*.md")):
            raise BatchError(f"{d} isn't merged yet: round {round_of(plan)} labels under it")
    if not plan.get("opens_after"):
        return
    from policylens.eval import row_freeze  # lazily: it imports the runner

    freeze = ROW_FREEZE if freeze is None else freeze
    if not row_freeze.complete(freeze):
        why = [f"not frozen: {', '.join(m)}" for m in [row_freeze.missing(freeze)] if m]
        why += row_freeze.check(freeze) if freeze.exists() else []
        raise BatchError(f"round {round_of(plan)} labels dev-test, so it opens only after the "
                         f"row freeze (D-042), and the record isn't complete: "
                         + "; ".join(why))  # fmt: skip


def make_adversarial_plan(side: Sequence[Mapping], split: Mapping[str, str | Sequence[str]],
                          labeled_by: Mapping[str, set[str]],
                          read_together: Collection[str] = ()) -> dict:  # fmt: skip
    """The adversarial round: every copy in the side file, assigned by `split`. A gold source's
    copies go to one person, never one of its labelers (`labeled_by`), and are pre-filled. A
    silver source's copies are blank and go one per person (a tuple of distinct handles, dealt
    in case-ID order), except a source in `read_together`, which one person keeps."""
    annotators = ["deva", "teja", "ishan"]
    sources = {r["derived_from"]: r["source_pool"] for r in side}
    copies: dict[str, list[str]] = {}
    for r in side:
        copies.setdefault(r["derived_from"], []).append(r["case_id"])
    problems = [f"{s}: no labeler in the split" for s in sorted(sources.keys() - split.keys())]
    problems += [f"{s}: in the split, but no copy of it"
                 for s in sorted(split.keys() - sources.keys())]  # fmt: skip
    owner: dict[str, str] = {}
    for src, who in sorted(split.items()):
        if src not in sources:
            continue
        mine = sorted(copies[src])
        handles = [who] if isinstance(who, str) else list(who)
        if bad := [h for h in handles if h not in annotators]:
            problems.append(f"{src}: {', '.join(bad)} isn't an annotator")
            continue
        if sources[src] == "gold":
            if not isinstance(who, str):
                problems.append(f"{src}: a gold source's copies go to one person")
                continue
            if who in labeled_by.get(src, set()):
                problems.append(f"{src}: {who} labeled the source, so can't confirm its copies")
                continue
            owner.update({c: who for c in mine})
        elif isinstance(who, str):
            if len(mine) > 1 and src not in read_together:
                problems.append(f"{src}: {len(mine)} copies of one silver source to {who}; "
                                "deal them to different people")  # fmt: skip
                continue
            owner.update({c: who for c in mine})
        else:
            if len(handles) != len(mine) or len(set(handles)) != len(handles):
                problems.append(f"{src}: its {len(mine)} copies need {len(mine)} different "
                                f"people, not {handles}")  # fmt: skip
                continue
            owner.update(dict(zip(mine, handles, strict=True)))
    if problems:
        raise BatchError("\n".join(problems))
    single = {h: sorted(c for c, o in owner.items() if o == h) for h in annotators}
    return {
        "version": "adversarial-v2",
        "round": ADVERSARIAL,
        "rule": "a gold source's copies to one person other than its labelers, pre-filled from "
        "its settled gold; a silver source's copies blank, at most one per person (dealt in "
        "case-ID order), except read_together; one labeler per copy, no kappa",
        "annotators": annotators,
        "shared": [],
        "single": single,
        "prefill": sorted(r["case_id"] for r in side if r["source_pool"] == "gold"),
        "blank": sorted(r["case_id"] for r in side if r["source_pool"] == "silver"),
        "by_source": {k: (v if isinstance(v, str) else list(v)) for k, v in sorted(split.items())},
        "read_together": sorted(read_together),
        "opens_after": "row freeze (D-042)",
        "prefill_opens_after": "round 2b collect",
        "gold": "data/gold/adversarial_dev.jsonl",
        "unblinded": [],
    }


def collected(plan: Mapping, tree: CriteriaTree, labels_dir: Path, gold: Path) -> list[str]:
    """Why `plan`'s round isn't collected yet (empty when it is): every annotator's sealed
    file committed to `labels_dir`, complete, and merged into `gold`."""
    why = []
    for h in plan["annotators"]:
        path = labels_dir / f"{h}.jsonl"
        if not path.exists():
            why.append(f"{h}'s round-{round_of(plan)} labels aren't committed ({path.name})")
            continue
        mine = [GoldLabel.model_validate_json(x) for x in
                path.read_text(encoding="utf-8").splitlines() if x]  # fmt: skip
        if progress(plan, mine, tree, h) != (len(plan["shared"]), len(plan["single"][h])):
            why.append(f"{h}'s round-{round_of(plan)} batch is incomplete")
    if not why:
        merged = {(x.case_id, x.criterion_id, x.annotator) for x in read_labels(gold)}
        for h in plan["annotators"]:
            text = (labels_dir / f"{h}.jsonl").read_text(encoding="utf-8")
            if any(
                (x.case_id, x.criterion_id, x.annotator) not in merged
                for x in map(GoldLabel.model_validate_json, filter(None, text.splitlines()))
            ):
                why.append(f"{h}'s round-{round_of(plan)} labels aren't collected into "
                           f"{gold.name}")  # fmt: skip
    return why


def gold_path(rnd: str) -> Path:
    """Where a round's collected labels go: the adversarial copies' own file, else dev's."""
    return GOLD_ADVERSARIAL if rnd == ADVERSARIAL else config.GOLD_DEV


def round_cases(plan: Mapping) -> list[PARequest]:
    """The cases a round labels: the adversarial copies for that round, else dev's."""
    if round_of(plan) == ADVERSARIAL:
        return case_io.read_cases(case_io.dev_path(ADVERSARIAL))
    return _dev_inputs()[1]


def export_adversarial(plan: Mapping, tree: CriteriaTree, out: Path, handles: Sequence[str],
                       gold: Path = config.GOLD_DEV) -> dict[str, dict]:  # fmt: skip
    """Each handle's sheets: blank for a silver source's copy; pre-filled for a gold source's,
    only once round 2b is collected and the source's gold resolves. Returns counts and, for
    pre-filled sheets, the leaves to decide again (IDs only)."""
    from policylens.data import pt_missing as pm
    from policylens.data.notes import generate as g
    from policylens.eval.derive import resolve
    from policylens.labels import prefill

    copies = {c.case_id: c for c in round_cases(plan)}
    side = {r["case_id"]: r for r in map(json.loads,
            SIDE_FILE.read_text(encoding="utf-8").splitlines())}  # fmt: skip
    r2b = json.loads(ROUND_PLANS["2b"].read_text(encoding="utf-8"))
    _, _, r2b_labels = round_dirs(r2b)
    waiting = collected(r2b, tree, r2b_labels, gold)
    report: dict[str, dict] = {}
    for h in handles:
        mine = plan["single"][h]
        blank = [c for c in mine if c in plan["blank"]]
        sheets.export([copies[c] for c in blank], tree, out / h)
        rep = {"blank": len(blank), "prefill": 0, "prefill_assigned": len(mine) - len(blank),
               "waiting": waiting, "redecide": {}}  # fmt: skip
        pre = [c for c in mine if c in plan["prefill"]]
        if pre and not waiting:
            src_ids = {side[c]["derived_from"] for c in pre}
            dev = {c.case_id: c for c in case_io.read_cases(case_io.dev_path("dev-test"))}
            records = {r["case_id"]: r for r in g.read_records(g.record_path("dev-test"))}
            res = pm.load_resources(g.COHORT_DIR / "facts.jsonl", g.COHORT_DIR,
                                    {dev[s].patient_id for s in src_ids})  # fmt: skip
            labels = [x for x in read_labels(gold) if x.case_id in src_ids]
            for c in pre:
                s = side[c]["derived_from"]
                made = prefill.rebuild(copies[c], side[c], dev[s], records[s],
                                       res[dev[s].patient_id])  # fmt: skip
                made.source.update(side[c])
                mine_gold = {k[1]: v for k, v in resolve([x for x in labels if x.case_id == s])
                             .items()}  # fmt: skip
                rep["redecide"][c] = [x[0] for x in prefill.export(made, dev[s], mine_gold, tree,
                                                                   out / h)]  # fmt: skip
                rep["prefill"] += 1
        report[h] = rep
    return report


def assigned(plan: Mapping, handle: str) -> list[str]:
    return list(plan["shared"]) + list(plan["single"][handle])


def status(plan: Mapping, labels: Sequence[GoldLabel], tree: CriteriaTree) -> dict:
    done: dict[tuple[str, str], set[str]] = {}
    for x in human(labels):
        done.setdefault((x.annotator, x.case_id), set()).add(x.criterion_id)

    def complete(h, c):
        return set(case_leaves(plan, tree, c)) <= done.get((h, c), set())

    per = {}
    for h in plan["annotators"]:
        mine = assigned(plan, h)
        per[h] = {"assigned": len(mine),
                  "started": sum((h, c) in done for c in mine),
                  "complete": sum(complete(h, c) for c in mine)}  # fmt: skip
    shared_done = [c for c in plan["shared"] if all(complete(h, c) for h in plan["annotators"])]
    single_done = [c for h, cs in plan["single"].items() for c in cs if complete(h, c)]
    return {"per_annotator": per, "shared_complete": len(shared_done),
            "single_complete": len(single_done),
            "gold_cases": len(shared_done) + len(single_done)}  # fmt: skip


# --- sealing and collecting ------------------------------------------------------------------


def seal(plan: Mapping, handle: str, sheet_dir: Path, cases: Sequence[PARequest],
         tree: CriteriaTree, on: date) -> list[GoldLabel]:  # fmt: skip
    """Every started sheet of one annotator's batch, imported as their labels. A sheet with no
    status filled in is not started and is skipped; any problem in a started sheet refuses."""
    if handle not in plan["annotators"]:
        raise BatchError(f"{handle} is not an annotator in the plan")
    labels, problems = [], []
    for cid in assigned(plan, handle):
        path = sheet_dir / f"{cid}.csv"
        if not path.exists():
            continue
        text = path.read_text(encoding=sheets.SHEET_ENCODING)
        if not any(r.get("status", "").strip() for r in csv.DictReader(io.StringIO(text))):
            continue
        try:
            flags = sheets.red_flags_for(tree)
            labels += sheets.import_sheet(text, cases, tree, handle, on, flags,
                                          case_leaves(plan, tree, cid))  # fmt: skip
        except sheets.SheetError as e:
            problems += [f"{path.name}: {x}" for x in e.problems]
    if problems:
        raise BatchError("\n".join(problems))
    return labels


def sealed_text(labels: Sequence[GoldLabel]) -> str:
    """One label per line, sorted, so the same labels always give the same bytes and hash."""
    lines = sorted((x.case_id, x.criterion_id, x.model_dump_json()) for x in labels)
    return "".join(line + "\n" for *_, line in lines)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def progress(plan: Mapping, labels: Sequence[GoldLabel], tree: CriteriaTree,
             handle: str) -> tuple[int, int]:  # fmt: skip
    """(shared cases complete, single cases complete) for one annotator."""
    done: dict[str, set[str]] = {}
    for x in labels:
        if x.annotator == handle:
            done.setdefault(x.case_id, set()).add(x.criterion_id)
    complete = {c for c, crits in done.items() if set(case_leaves(plan, tree, c)) <= crits}
    return len(complete & set(plan["shared"])), len(complete & set(plan["single"][handle]))


def collect(plan: Mapping, texts: Mapping[str, str], tree: CriteriaTree,
            expect: Mapping[str, str]) -> list[GoldLabel]:  # fmt: skip
    """The three sealed files ({file name: text}) checked and merged: each holds one plan
    annotator's labels only, its hash is the one they posted, all three are there, and each
    has every shared case complete, so no shared label is read before all three are in."""
    problems, labels, seen = [], [], {}
    for name, text in sorted(texts.items()):
        mine = [GoldLabel.model_validate_json(x) for x in text.splitlines() if x]
        who = {x.annotator for x in mine}
        if len(who) != 1 or not who <= set(plan["annotators"]):
            problems.append(f"{name}: holds labels of {sorted(who)}, not one plan annotator")
            continue
        (h,) = who
        if h in seen:
            problems.append(f"{name}: a second file for {h} ({seen[h]})")
            continue
        seen[h] = name
        if h not in expect:
            problems.append(f"{name}: no posted hash for {h}; pass --expect {h}=<sha256>")
        elif expect[h] != sha256(text):
            problems.append(f"{name}: its hash isn't the one {h} posted")
        shared, _ = progress(plan, mine, tree, h)
        if shared < len(plan["shared"]):
            problems.append(f"{name}: {h} has {shared} of {len(plan['shared'])} shared cases")
        labels += mine
    if missing := sorted(set(plan["annotators"]) - set(seen)):
        problems.append(f"no sealed file from {missing}")
    if problems:
        raise BatchError("\n".join(problems))
    return labels


def _dev_inputs():
    records, cases = [], []
    for p in ORDER:
        rp = GEN_RECORDS / f"{p}.jsonl"
        if rp.exists():
            records += [json.loads(x) for x in rp.read_text(encoding="utf-8").splitlines() if x]
        cp = case_io.dev_path(p)
        if cp.exists():
            cases += case_io.read_cases(cp)
    return records, cases


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--annotators", nargs="+", required=True)
    p.add_argument(
        "--unblinded",
        nargs="*",
        default=[],
        help="annotators who saw validation's plan (D-033): no validation singles",
    )
    p.add_argument("--replace", action="store_true")
    p2 = sub.add_parser("plan-round2", help="rounds 2a and 2b (D-040, D-042), from round 1's")
    p2.add_argument("--replace", action="store_true")
    e = sub.add_parser("export")
    e.add_argument("--tree", type=Path, required=True)
    e.add_argument("--out", type=Path, help="default: .cache/labeling/round<n>")
    e.add_argument("--annotator", help="export only this annotator's cases (each person runs "
                   "the export on their own machine)")  # fmt: skip
    s = sub.add_parser("status")
    s.add_argument("--tree", type=Path, required=True)
    s.add_argument("--labels", type=Path, help="default: the round's gold file (gold_path)")
    s.add_argument("--round", choices=("1", *ROUND_PLANS), default="1")
    se = sub.add_parser("seal")
    se.add_argument("--annotator", required=True)
    se.add_argument("--tree", type=Path, required=True)
    se.add_argument("--sheets", type=Path, help="default: .cache/labeling/round<n>/<annotator>")
    se.add_argument("--labeled-on", type=date.fromisoformat, default=date.today())
    co = sub.add_parser("collect")
    co.add_argument("--tree", type=Path, required=True)
    co.add_argument("--expect", nargs="+", required=True, help="<handle>=<sha256>, as posted")
    co.add_argument(
        "--labels",
        type=Path,
        nargs="+",
        help="default: data/gold/labels[/round<n>]/<handle>.jsonl for each annotator",
    )
    co.add_argument("--out", type=Path,
                    help="default: data/gold/dev.jsonl; the adversarial round's, "
                         "data/gold/adversarial_dev.jsonl")  # fmt: skip
    pa = sub.add_parser("plan-adversarial", help="the adversarial copies' round (B10.1)")
    pa.add_argument("--replace", action="store_true")
    for x in (e, se, co):
        x.add_argument("--round", choices=("1", *ROUND_PLANS), default="1")
    a = ap.parse_args()
    try:
        if a.cmd == "plan":
            records, cases = _dev_inputs()
            order = gold_order(splits.load(), records, cases)
            print(write_plan(make_plan(order, a.annotators, a.unblinded), replace=a.replace))
            return
        if a.cmd == "plan-round2":
            records, cases = _dev_inputs()
            order = gold_order(splits.load(), records, cases)
            base = json.loads(PLAN.read_text(encoding="utf-8"))
            for name, make in (("2a", make_round2a), ("2b", make_round2b)):
                r2 = make(base, order)
                print(write_plan(r2, ROUND_PLANS[name], replace=a.replace))
                print(f"  {name}: {len(r2['shared'])} shared, singles "
                      f"{ {h: len(cs) for h, cs in r2['single'].items()} }, "
                      f"{len(r2['full'])} labeled in full")  # fmt: skip
            return
        if a.cmd == "plan-adversarial":
            side = [json.loads(x) for x in SIDE_FILE.read_text(encoding="utf-8").splitlines()]
            # a source's single labeler in round 1 or 2b; a shared source's labelers are all
            # three, so anyone may confirm its copies
            gold_by: dict[str, set[str]] = {}
            for name in ("1", "2b"):
                rp = json.loads((PLAN if name == "1" else ROUND_PLANS[name]).read_text("utf-8"))
                for h, cs in rp["single"].items():
                    for c in cs:
                        gold_by.setdefault(c, set()).add(h)
            plan = make_adversarial_plan(side, ADVERSARIAL_SPLIT, gold_by,
                                         ADVERSARIAL_READ_TOGETHER)  # fmt: skip
            print(write_plan(plan, ROUND_PLANS[ADVERSARIAL], replace=a.replace))
            print(f"  {len(plan['blank'])} blank, {len(plan['prefill'])} pre-filled: "
                  f"{ {h: len(cs) for h, cs in plan['single'].items()} }")  # fmt: skip
            return
        rnd = getattr(a, "round", "1")
        plan = json.loads((PLAN if rnd == "1" else ROUND_PLANS[rnd]).read_text(encoding="utf-8"))
        sheet_dir, sealed_dir, labels_dir = round_dirs(plan)
        tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
        try:
            sheets.require_frozen(tree)  # D-032, before any sheet, seal or collect
        except ValueError as e:
            raise BatchError(str(e)) from None
        if a.cmd == "export" and rnd == ADVERSARIAL:
            require_open(plan)
            if a.annotator and a.annotator not in plan["annotators"]:
                raise BatchError(f"{a.annotator} is not an annotator in the plan")
            handles = [a.annotator] if a.annotator else plan["annotators"]
            out_dir = a.out or sheet_dir
            for h, r in export_adversarial(plan, tree, out_dir, handles).items():
                print(f"{h}: {r['blank']} blank sheets; {r['prefill']} of "
                      f"{r['prefill_assigned']} pre-filled in {out_dir / h}")  # fmt: skip
                if r["prefill_assigned"] and r["waiting"]:
                    print("  pre-filled sheets wait for round 2b's collect: "
                          + "; ".join(r["waiting"]))  # fmt: skip
                for c, leaves in r["redecide"].items():
                    if leaves:
                        print(f"  {c}: decide again {leaves}")
        elif a.cmd == "export":
            require_open(plan)
            out_dir = a.out or sheet_dir
            _, cases = _dev_inputs()
            by_id = {c.case_id: c for c in cases}
            if a.annotator and a.annotator not in plan["annotators"]:
                raise BatchError(f"{a.annotator} is not an annotator in the plan")
            for h in [a.annotator] if a.annotator else plan["annotators"]:
                for c in assigned(plan, h):
                    sheets.export([by_id[c]], tree, out_dir / h, case_leaves(plan, tree, c))
                print(f"{h}: {len(assigned(plan, h))} cases in {out_dir / h}")
        elif a.cmd == "seal":
            cases = round_cases(plan)
            labels = seal(plan, a.annotator, a.sheets or sheet_dir / a.annotator, cases, tree,
                          a.labeled_on)  # fmt: skip
            text = sealed_text(labels)
            out = sealed_dir / f"{a.annotator}.jsonl"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
            shared, single = progress(plan, labels, tree, a.annotator)
            print(
                f"{a.annotator}: {shared} of {len(plan['shared'])} shared and {single} of "
                f"{len(plan['single'][a.annotator])} single cases complete, in {out}"
            )
            print(f"sha256 {sha256(text)}")
            print("Post only this hash. Share the file once all three hashes are posted.")
        elif a.cmd == "collect":
            expect = dict(x.split("=", 1) for x in a.expect)
            paths = a.labels or [labels_dir / f"{h}.jsonl" for h in plan["annotators"]]
            texts = {p.name: p.read_text(encoding="utf-8") for p in paths}
            require_open(plan)  # nobody's labels are merged before the round's rulings are in
            labels = collect(plan, texts, tree, expect)
            out = a.out or gold_path(rnd)
            sheets.merge(out, labels)  # a relabel replaces the unit's earlier label
            print(f"{len(labels)} labels from {len(texts)} sealed files merged into {out}; "
                  f"hashes match")  # fmt: skip
        else:
            path = a.labels or gold_path(rnd)
            labels = read_labels(path) if path.exists() else []
            r = status(plan, labels, tree)
            print(json.dumps(r, indent=2))
            if r["shared_complete"] == len(plan["shared"]):
                print("shared cases complete: run policylens.labels.agreement next")
    except BatchError as err:
        raise SystemExit(f"refused: {err}") from err


if __name__ == "__main__":
    main()
