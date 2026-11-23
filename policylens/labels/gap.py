"""The silver-gold gap (B10.2): how far silver labels, which record what the generator meant,
sit from people's labels on the same cases (experiment cards, "By label"; card F2's datasheet
gap; PLAN.md §12, Week 10).

No case has both labels as committed: the gold pool's cases get no silver labels (silver.build).
`silver_for` derives them by the same rules from the cases' generation records, with no model
call, for the comparison only; they never join silver_dev.jsonl, so no system trains on or is
scored against them. `compare` then reports, against the resolved gold label (derive.resolve):
- per leaf, status agreement with Cohen's kappa and the full status table, with NOT_MET against
  NOT_DOCUMENTED counted on its own (D-002);
- per case, the outcome each derives (decide.status_outcome), and the cases silver approves
  that gold doesn't: how far a bound reported on silver can be trusted (D-045);
- evidence: gold's ENTAILED spans that silver cites, silver's ENTAILED spans gold confirms, and
  the support label on spans both cite, matched as evidence_recall matches;
- the same, per difficulty type, from what the generator planted on the leaf (the manifest).

Every proportion carries a Wilson interval. The report holds IDs, statuses and counts, never case
text (docs/specs/silver-gold-gap.md).

    uv run python -m policylens.labels.gap --part validation --annotator <h> --tree <tree.json> \
        --concept-map <map.json> --red-flags <red_flags.json> --generated-on 2026-10-30
    uv run python -m policylens.labels.gap --part dev-test ...

When each part may run (Track C, Nov 15), so no labeler sees silver's reading of a case they
still label: validation once the person running it has sealed their round-2b batch; dev-test
and the adversarial copies once all three round-2b files are sealed, collected and merged. It
writes the silver labels and the report to data/gap/, which no training or scored run reads.
"""

import argparse
import json
import subprocess
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path

from policylens import config, decide
from policylens.eval.derive import resolve
from policylens.eval.metrics import _recovered  # the matching evidence_recall uses
from policylens.eval.wilson import Proportion, wilson
from policylens.labels import adversarial_pool, batches, silver
from policylens.labels.agreement import cohen_kappa, read_labels
from policylens.schemas import CriteriaTree, GoldLabel, InjectionManifest, PARequest
from policylens.schemas.manifest import ManifestCriterion

MISSING_PAIR = {"NOT_MET", "NOT_DOCUMENTED"}  # never collapsed (D-002), so counted apart
HARD = ("VAGUE_DURATION", "CONTRADICTION", "BURIED", "NEAR_MISS", "COMPOUND_NEGATION",
        "NOT_DOCUMENTED")  # fmt: skip


def silver_for(records: Sequence[Mapping], cases: Sequence[PARequest], tree: CriteriaTree,
               leaf_map: Mapping[str, silver.Rule], fallback: date | None = None,
               templates: Mapping[str, str] = {}  # noqa: B006
               ) -> tuple[list[InjectionManifest], list[GoldLabel]]:  # fmt: skip
    """The manifests, and silver labels, of cases outside the silver pool (gold or
    adversarial), by the silver rules. silver.build labels only silver-pool cases, so each
    case is passed as one; the labels are the comparison's, and go to data/gap/ only."""
    as_silver = [c.model_copy(update={"pool": "silver"}) for c in cases]
    return silver.build(records, as_silver, tree, leaf_map, fallback, templates)


def kinds(c: ManifestCriterion) -> list[str]:
    """The difficulty types the generator planted on one leaf: its injections, a compound
    negation (a CMP- template), and not documented; PLAIN when there is none."""
    out = {p.injection for p in c.planted if p.injection != "NONE"}
    if any((p.template_id or "").startswith("CMP-") for p in c.planted):
        out.add("COMPOUND_NEGATION")
    if c.intended_status == "NOT_DOCUMENTED":
        out.add("NOT_DOCUMENTED")
    return sorted(out) or ["PLAIN"]


def _p(p: Proportion) -> dict:
    return asdict(p)


def _silver_units(labels: Sequence[GoldLabel]) -> dict[tuple[str, str], GoldLabel]:
    out = {}
    for x in labels:
        if not x.annotator.startswith("silver:"):
            raise ValueError(f"{x.case_id} {x.criterion_id}: {x.annotator} isn't a silver label")
        if (x.case_id, x.criterion_id) in out:
            raise ValueError(f"{x.case_id} {x.criterion_id}: two silver labels")
        out[(x.case_id, x.criterion_id)] = x
    return out


def _statuses(pairs: Sequence[tuple[str, str]]) -> dict:
    """Agreement, kappa and the status table for (gold, silver) status pairs."""
    gold, sil = [g for g, _ in pairs], [s for _, s in pairs]
    table: dict[str, Counter] = defaultdict(Counter)
    for g, s in pairs:
        table[g][s] += 1
    return {
        "n": len(pairs),
        "agreement": _p(wilson(sum(g == s for g, s in pairs), len(pairs))),
        "kappa": cohen_kappa(gold, sil)[1] if pairs else None,
        "table": {g: dict(sorted(c.items())) for g, c in sorted(table.items())},
        "not_met_vs_not_documented": sum({g, s} == MISSING_PAIR for g, s in pairs),
    }


def _by(keyed: Mapping[str, list[tuple[str, str]]]) -> dict:
    out = {k: _statuses(v) for k, v in sorted(keyed.items())}
    out["overall"] = _statuses([p for v in keyed.values() for p in v])
    return out


def _evidence(units, gold, sil, texts) -> dict:
    """Per leaf: gold's ENTAILED spans silver cites (any stance, as evidence_recall), silver's
    ENTAILED spans gold confirms (same stance), and the support labels where both cite a span."""
    rec_hit, rec_n, conf_hit, conf_n = Counter(), Counter(), Counter(), Counter()
    sup: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key in units:
        cid, g, s = key[1], gold[key], sil[key]
        s_ent = [e.span for e in s.evidence if e.support == "ENTAILED"]
        for e in g.evidence:
            text = texts[e.span.document_id]
            if e.support == "ENTAILED":
                rec_n[cid] += 1
                rec_hit[cid] += _recovered(e.span, s_ent, text)
            if both := [x for x in s.evidence if x.stance == e.stance
                        and _recovered(e.span, [x.span], text)]:  # fmt: skip
                sup[cid].append((e.support, both[0].support))
        for x in s.evidence:
            if x.support != "ENTAILED":
                continue
            g_ent = [e.span for e in g.evidence if e.support == "ENTAILED" and e.stance == x.stance]
            conf_n[cid] += 1
            conf_hit[cid] += _recovered(x.span, g_ent, texts[x.span.document_id])
    leaves = sorted(rec_n.keys() | conf_n.keys() | sup.keys())

    def per(hit, n):
        out = {c: _p(wilson(hit[c], n[c])) for c in leaves}
        out["overall"] = _p(wilson(sum(hit.values()), sum(n.values())))
        return out

    support = {c: _support(sup[c]) for c in leaves}
    support["overall"] = _support([p for v in sup.values() for p in v])
    return {"gold_cited_by_silver": per(rec_hit, rec_n),
            "silver_confirmed_by_gold": per(conf_hit, conf_n), "support": support}  # fmt: skip


def _support(pairs: Sequence[tuple[str, str]]) -> dict:
    table: dict[str, Counter] = defaultdict(Counter)
    for g, s in pairs:
        table[g][s] += 1
    return {"agreement": _p(wilson(sum(g == s for g, s in pairs), len(pairs))),
            "table": {g: dict(sorted(c.items())) for g, c in sorted(table.items())}}  # fmt: skip


def _outcomes(tree, units, gold, sil, red_flags) -> dict:
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    by_case: dict[str, dict[str, dict]] = defaultdict(lambda: {"gold": {}, "silver": {}})
    for case_id, cid in units:
        by_case[case_id]["gold"][cid] = _judged(leaves[cid], gold[(case_id, cid)].status)
        by_case[case_id]["silver"][cid] = _judged(leaves[cid], sil[(case_id, cid)].status)
    pairs = {}
    for case_id, st in sorted(by_case.items()):
        if missing := sorted(leaves.keys() - st["gold"].keys()):
            raise ValueError(f"{case_id}: no gold and silver label for {missing}")
        pairs[case_id] = tuple(decide.status_outcome(tree, st[k], red_flags=red_flags)[0]
                               for k in ("gold", "silver"))  # fmt: skip
    table: dict[str, Counter] = defaultdict(Counter)
    for g, s in pairs.values():
        table[g][s] += 1
    approved = [g for g, s in pairs.values() if s == "AUTO_APPROVE"]
    gold_approved = [s for g, s in pairs.values() if g == "AUTO_APPROVE"]
    return {
        "n": len(pairs),
        "agreement": _p(wilson(sum(g == s for g, s in pairs.values()), len(pairs))),
        "table": {g: dict(sorted(c.items())) for g, c in sorted(table.items())},
        # of the cases silver approves, those gold doesn't: silver's false approvals
        "silver_approves_gold_doesnt": _p(
            wilson(sum(g != "AUTO_APPROVE" for g in approved), len(approved))
        ),  # fmt: skip
        "gold_approves_silver_doesnt": _p(
            wilson(sum(s != "AUTO_APPROVE" for s in gold_approved), len(gold_approved))
        ),  # fmt: skip
        "disagreements": [[c, g, s] for c, (g, s) in pairs.items() if g != s],
    }


def _judged(leaf, status: str) -> str:
    # A JUDGMENT or UNRESOLVABLE leaf counts as NEEDS_JUDGMENT on both sides, as derive.py reads
    # gold, so a typed leaf never shows as a disagreement
    return "NEEDS_JUDGMENT" if leaf.type in decide.ALWAYS_ESCALATE else status


def compare(gold: Sequence[GoldLabel], silver_labels: Sequence[GoldLabel], tree: CriteriaTree,
            cases: Sequence[PARequest], *, red_flags: Collection[str],
            manifests: Sequence[InjectionManifest] = (),
            unblinded: Collection[str] = ()) -> dict:  # fmt: skip
    """The gap on every case gold labels. Each gold case needs a silver label on every leaf
    gold has; silver labels of cases gold doesn't label are left out. With `unblinded`
    (D-033), the status block is also given without the units whose gold label came from one."""
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    gold_units = resolve(gold, unblinded=unblinded)
    sil = _silver_units(silver_labels)
    if missing := sorted(k for k in gold_units if k not in sil):
        raise ValueError(f"{len(missing)} gold labels have no silver label, e.g. {missing[0]}")
    units = sorted(gold_units)
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    if absent := sorted({k[0] for k in units} - {c.case_id for c in cases}):
        raise ValueError(f"no case for {absent[:3]}")

    def pair(k):
        leaf = leaves[k[1]]
        return _judged(leaf, gold_units[k].status), _judged(leaf, sil[k].status)

    def by_leaf(keys):
        keyed: dict[str, list] = defaultdict(list)
        for k in keys:
            keyed[k[1]].append(pair(k))
        return _by(keyed)

    report = {
        "cases": len({k[0] for k in units}),
        "units": len(units),
        "status": by_leaf(units),
        "status_disagreements": [[*k, *pair(k)] for k in units if pair(k)[0] != pair(k)[1]],
        "outcome": _outcomes(tree, units, gold_units, sil, red_flags),
        "evidence": _evidence(units, gold_units, sil, texts),
    }
    if unblinded:
        blind = [k for k in units if gold_units[k].annotator not in unblinded]
        report["labels_from_unblinded"] = len(units) - len(blind)
        report["status_blind"] = by_leaf(blind)
    if manifests:
        planted = {(m.case_id, c.criterion_id): kinds(c) for m in manifests for c in m.criteria}
        by_kind: dict[str, list] = defaultdict(list)
        for k in units:
            for kind in planted.get(k, ["NO_MANIFEST"]):
                by_kind[kind].append(pair(k))
        report["status_by_kind"] = _by(by_kind)
        hard = {k[0] for k in units if set(planted.get(k, ())) & set(HARD)}
        report["cases_with_a_hard_injection"] = len(hard)
    return report


# --- the command ----------------------------------------------------------------------------

GAP_DIR = config.DATA_DIR / "gap"
GOLD_ADVERSARIAL = config.GOLD_DIR / "adversarial_dev.jsonl"
# part -> (partition of its cases and generation records, the pool compared, its gold labels)
PARTS = {
    "validation": ("validation", "gold", config.GOLD_DEV),
    "dev-test": ("dev-test", "gold", config.GOLD_DEV),
    "adversarial": ("adversarial", "adversarial", GOLD_ADVERSARIAL),
}


def require_seals(part: str, plan: Mapping, tree: CriteriaTree, annotator: str, *,
                  sealed_dir: Path, labels_dir: Path, gold: Path) -> None:  # fmt: skip
    """Track C's timing (Nov 15). Validation: `annotator`'s round-2b batch is sealed and
    complete. Dev-test and the copies: every round-2b annotator's sealed file is collected,
    complete, and merged into the gold labels. Raises GapError otherwise."""
    if annotator not in plan["annotators"]:
        raise GapError(f"{annotator} isn't a round-{batches.round_of(plan)} annotator")

    def complete(h: str, path: Path) -> str | None:
        if not path.exists():
            return f"{h} hasn't sealed round {batches.round_of(plan)} ({path.name} is missing)"
        mine = [GoldLabel.model_validate_json(x) for x in path.read_text(encoding="utf-8")
                .splitlines() if x]  # fmt: skip
        shared, single = batches.progress(plan, mine, tree, h)
        if (shared, single) != (len(plan["shared"]), len(plan["single"][h])):
            return f"{h}'s sealed batch is incomplete ({shared} shared, {single} single)"
        return None

    if part == "validation":
        if why := complete(annotator, sealed_dir / f"{annotator}.jsonl"):
            raise GapError(f"validation runs after your round-2b seal: {why}")
        return
    why = [w for h in plan["annotators"] if (w := complete(h, labels_dir / f"{h}.jsonl"))]
    if not why:
        merged = {(x.case_id, x.criterion_id, x.annotator) for x in read_labels(gold)}
        for h in plan["annotators"]:
            text = (labels_dir / f"{h}.jsonl").read_text(encoding="utf-8")
            if any(
                (x.case_id, x.criterion_id, x.annotator) not in merged
                for x in map(GoldLabel.model_validate_json, filter(None, text.splitlines()))
            ):
                why.append(f"{h}'s round-2b labels aren't collected into {gold.name}")  # fmt: skip
    if why:
        raise GapError(f"{part} runs only after all three round-2b seals: " + "; ".join(why))


class GapError(Exception):
    pass


def run(part: str, cases: Sequence[PARequest], records: Sequence[Mapping],
        gold: Sequence[GoldLabel], tree: CriteriaTree, leaf_map: Mapping[str, silver.Rule],
        templates: Mapping[str, str], red_flags: Collection[str], *,
        fallback: date | None = None, unblinded: Collection[str] = (),
        leave_out: Collection[str] = ()) -> tuple[list[GoldLabel], dict]:  # fmt: skip
    """The part's silver labels and report, on its pool's cases that gold labels, less
    `leave_out` (the adversarial copies the scored pool drops, adversarial_pool.dropped())."""
    partition, pool, _ = PARTS[part]
    labeled = {x.case_id for x in gold}
    left = sorted(c.case_id for c in cases if c.pool == pool and c.case_id in leave_out)
    mine = [c for c in cases if c.pool == pool and c.case_id in labeled
            and c.case_id not in leave_out]  # fmt: skip
    ids = {c.case_id for c in mine}
    manifests, sil = silver_for([r for r in records if r["case_id"] in ids], mine, tree,
                                leaf_map, fallback, templates)  # fmt: skip
    report = compare([x for x in gold if x.case_id in ids], sil, tree, mine,
                     red_flags=red_flags, manifests=manifests, unblinded=unblinded)  # fmt: skip
    head = {"part": part, "partition": partition, "pool": pool}
    if leave_out:
        head["left_out"] = left  # dropped from the scored pool, so not compared
    return sil, {**head, **report}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=config.REPO_ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


def main(argv: Sequence[str] | None = None, *, plan_path: Path = batches.ROUND_PLANS["2b"],
         out_dir: Path = GAP_DIR) -> int:  # fmt: skip
    from policylens.data import cases as case_io
    from policylens.data.notes import generate as g

    ap = argparse.ArgumentParser(description="The silver-gold gap (B10.2)")
    ap.add_argument("--part", required=True, choices=sorted(PARTS))
    ap.add_argument("--annotator", required=True, help="your handle, as in the round-2b plan")
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--concept-map", type=Path, required=True)
    ap.add_argument("--red-flags", type=Path, required=True)
    ap.add_argument("--generated-on", type=date.fromisoformat,
                    help="for generation records without the date (validation's)")  # fmt: skip
    a = ap.parse_args(argv)
    from policylens.eval.runner import refuse_holdout

    # every input path is checked before anything opens it (D-008)
    tree_path, map_path, flags_path = map(refuse_holdout, (a.tree, a.concept_map, a.red_flags))
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    partition, _, gold_path = PARTS[a.part]
    _, sealed_dir, labels_dir = batches.round_dirs(plan)
    try:
        require_seals(a.part, plan, tree, a.annotator, sealed_dir=sealed_dir,
                      labels_dir=labels_dir, gold=config.GOLD_DEV)  # fmt: skip
        if not gold_path.exists():
            raise GapError(f"no gold labels for the {a.part} part yet ({gold_path.name})")
    except GapError as e:
        raise SystemExit(f"refused: {e}") from None
    map_obj = json.loads(map_path.read_text(encoding="utf-8"))
    leaf_map, templates = silver.load_map(map_obj, tree), silver.load_templates(map_obj)
    red_flags = json.loads(flags_path.read_text(encoding="utf-8"))["red_flags"]
    base = json.loads(batches.PLAN.read_text(encoding="utf-8"))
    # D-033: one labeler saw the validation manifests, so only validation reports without them
    unblinded = base.get("unblinded", []) if a.part == "validation" else []
    # the adversarial part compares the scored pool only (B10.1, Nov 21)
    leave_out = adversarial_pool.dropped() if a.part == "adversarial" else set()
    sil, report = run(a.part, case_io.read_cases(case_io.dev_path(partition)),
                      g.read_records(g.record_path(partition)), read_labels(gold_path), tree,
                      leaf_map, templates, red_flags, fallback=a.generated_on,
                      unblinded=unblinded, leave_out=leave_out)  # fmt: skip
    # untracked files count too, as runner._dirty counts them
    report = {**report, "commit": _git("rev-parse", "HEAD"),
              "clean": not _git("status", "--porcelain")}  # fmt: skip
    silver.write_jsonl(out_dir / f"{a.part}.silver.jsonl", sil,
                       key=lambda x: (x.case_id, x.criterion_id))  # fmt: skip
    out = out_dir / f"{a.part}.report.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                   newline="\n")  # fmt: skip
    st, oc = report["status"]["overall"], report["outcome"]
    print(f"{a.part}: {report['cases']} cases, {report['units']} labels; status agreement "
          f"{st['agreement']['successes']}/{st['n']}, outcome agreement "
          f"{oc['agreement']['successes']}/{oc['n']}; silver approves where gold doesn't "
          f"{oc['silver_approves_gold_doesnt']['successes']}/"
          f"{oc['silver_approves_gold_doesnt']['n']}; wrote {out_dir.name}/{out.name}"
          + ("" if report["clean"] else " (uncommitted changes: not a result)"))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
