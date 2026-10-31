"""Silver labels: generation records -> per-leaf InjectionManifests -> silver GoldLabels
(B7.1; docs/specs/silver-labels.md, docs/difficulty-taxonomy.md "Silver labels").

    uv run python -m policylens.labels.silver --tree <tree.json> --concept-map <map.json>

Only silver-pool cases get silver labels; gold-pool labels come from people (D-007, D-020).
"""

import argparse
import json
import os
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.schemas import (
    CriteriaTree,
    Criterion,
    CriterionType,
    GoldLabel,
    InjectionManifest,
    LabeledSpan,
    PARequest,
)
from policylens.schemas.manifest import ManifestCriterion, PlantedSpan
from policylens.schemas.spans import SourceSpan
from policylens.verify.span import check_label, check_manifest

CONCEPTS = ("RF", "CONS", "TX", "ORD", "EXAM", "IMG", "PURPOSE")  # IMG, PURPOSE: the order
# PlantedSpan.role -> silver (stance, support); DISTRACTOR never becomes evidence (taxonomy).
EVIDENCE = {
    "SUPPORTING": ("SUPPORTS", "ENTAILED"),
    "REFUTING": ("REFUTES", "ENTAILED"),
    "NEAR_MISS": ("SUPPORTS", "NOT_ENTAILED"),
}
ALWAYS_JUDGMENT = (CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE)
DEV_PARTITIONS = tuple(p for p in splits.PARTITIONS if p != "holdout")
GEN_RECORDS = config.MANIFESTS_DIR / "concept"


class SilverError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


# --- the concept map ------------------------------------------------------------------------


def load_map(obj: Mapping, tree: CriteriaTree) -> dict[str, str]:
    """{leaf id: concept}, checked against the tree: every leaf mapped, nothing else."""
    problems = []
    if obj.get("tree_version") != tree.tree_version:
        problems.append(f"map is for tree {obj.get('tree_version')}, not {tree.tree_version}")
    leaves = obj.get("leaves") or {}
    ids = {n.id: n for n in tree.nodes()}
    for cid, concept in sorted(leaves.items()):
        if cid not in ids:
            problems.append(f"{cid}: not in the tree")
        elif ids[cid].operator != "LEAF":
            problems.append(f"{cid}: not a leaf")
        if concept not in CONCEPTS:
            problems.append(f"{cid}: unknown concept {concept!r}")
    unmapped = sorted(n.id for n in tree.leaves() if n.id not in leaves)
    if unmapped:
        problems.append(f"leaves no concept settles (ask Track A): {unmapped}")
    if problems:
        raise SilverError(problems)
    return dict(leaves)


# --- manifests ------------------------------------------------------------------------------


def manifest(record: Mapping, leaf_map: Mapping[str, str]) -> InjectionManifest:
    """The per-leaf manifest of one generation record."""
    gen = record["generator"]
    criteria = []
    for cid in sorted(leaf_map):
        concept = leaf_map[cid]
        planted = [
            PlantedSpan(
                span=SourceSpan(document_id=p["document_id"], start_char=p["start_char"],
                                end_char=p["end_char"], quote=p["quote"]),
                role=p["role"], injection=p["injection"], template_id=p["template_id"],
            )
            for p in record["planted"] if p["concept"] == concept
        ]  # fmt: skip
        criteria.append(ManifestCriterion(criterion_id=cid,
                                          intended_status=record["status"][concept],
                                          planted=planted))  # fmt: skip
    return InjectionManifest(case_id=record["case_id"], generator_model=gen["model"],
                             prompt_version=gen["prompt_version"], seed=int(gen["seed"]),
                             criteria=criteria)  # fmt: skip


def status_problems(m: InjectionManifest) -> list[str]:
    """The taxonomy's status rules. A contradiction is the exception: its intended status is
    the record's truth, so it is checked for its own shape instead, one SUPPORTING and one
    REFUTING CONTRADICTION span in different documents."""
    out = []
    for c in m.criteria:
        clash = [p for p in c.planted if p.injection == "CONTRADICTION"]
        if clash:
            sides = {p.role: p.span.document_id for p in clash}
            if set(sides) != {"SUPPORTING", "REFUTING"} or len(set(sides.values())) < 2:
                out.append(f"{m.case_id} {c.criterion_id}: a contradiction needs a SUPPORTING "
                           f"and a REFUTING side in different documents")  # fmt: skip
            continue
        roles = {p.role for p in c.planted}
        s = c.intended_status
        if s == "MET" and ("SUPPORTING" not in roles or "REFUTING" in roles):
            out.append(f"{m.case_id} {c.criterion_id}: MET needs SUPPORTING and no REFUTING")
        if s == "NOT_MET" and ("REFUTING" not in roles or "SUPPORTING" in roles):
            out.append(f"{m.case_id} {c.criterion_id}: NOT_MET needs REFUTING, no SUPPORTING")
        if s == "NOT_DOCUMENTED" and roles & {"SUPPORTING", "REFUTING"}:
            out.append(f"{m.case_id} {c.criterion_id}: NOT_DOCUMENTED has a settling span")
    return out


def checked_manifests(records: Sequence[Mapping], leaf_map: Mapping[str, str],
                      cases: Mapping[str, PARequest]) -> list[InjectionManifest]:  # fmt: skip
    """Every record's manifest, after check_manifest and the status rules; else raises."""
    out, problems = [], []
    for r in records:
        case = cases.get(r["case_id"])
        if case is None:
            problems.append(f"{r['case_id']}: no case for this generation record")
            continue
        try:
            m = manifest(r, leaf_map)
        except ValidationError as e:  # a span whose offsets don't fit its quote, say
            problems.append(f"{r['case_id']}: malformed record: {e.errors()[0]['msg']}")
            continue
        problems += [f"{m.case_id} {cid}: planted span {why}"
                     for cid, why in check_manifest(m, case)]  # fmt: skip
        problems += status_problems(m)
        out.append(m)
    if problems:
        raise SilverError(problems)
    return out


# --- silver labels --------------------------------------------------------------------------


def needs_judgment(c: ManifestCriterion, leaf: Criterion) -> bool:
    """THE open rule (taxonomy, "NEEDS_JUDGMENT in silver"; awaiting Track C): a planted
    contradiction, or a leaf that always needs judgment. If Track C adds NEEDS_JUDGMENT to
    intended_status instead, only this function changes."""
    return leaf.type in ALWAYS_JUDGMENT or any(p.injection == "CONTRADICTION"
                                               for p in c.planted)  # fmt: skip


def silver_labels(m: InjectionManifest, tree: CriteriaTree, case: PARequest, labeled_on: date,
                  rule: Callable[[ManifestCriterion, Criterion], bool] = needs_judgment
                  ) -> list[GoldLabel]:  # fmt: skip
    if case.pool != "silver":
        raise SilverError([f"{case.case_id}: a {case.pool} case gets no silver labels"])
    out = []
    for c in m.criteria:
        evidence, seen = [], set()
        for p in c.planted:
            if p.role not in EVIDENCE:
                continue
            stance, support = EVIDENCE[p.role]
            key = (p.span.document_id, p.span.start_char, p.span.end_char, stance)
            if key in seen:
                continue
            seen.add(key)
            evidence.append(LabeledSpan(span=p.span, stance=stance, support=support))
        status = "NEEDS_JUDGMENT" if rule(c, tree.node(c.criterion_id)) else c.intended_status
        label = GoldLabel(case_id=m.case_id, criterion_id=c.criterion_id, status=status,
                          evidence=evidence, annotator=f"silver:{m.prompt_version}",
                          labeled_on=labeled_on)  # fmt: skip
        if bad := check_label(label, case):
            raise SilverError([f"{m.case_id} {c.criterion_id}: silver span {bad}"])
        out.append(label)
    return out


def labeled_on(record: Mapping, fallback: date | None) -> date:
    if record.get("generated_on"):
        return date.fromisoformat(record["generated_on"])
    if fallback is None:
        raise SilverError([f"{record['case_id']}: no generated_on; pass --generated-on"])
    return fallback


def build(records: Sequence[Mapping], cases: Sequence[PARequest], tree: CriteriaTree,
          leaf_map: Mapping[str, str], fallback: date | None = None
          ) -> tuple[list[InjectionManifest], list[GoldLabel]]:  # fmt: skip
    """Manifests for every record, and silver labels for its silver-pool cases."""
    by_id = {c.case_id: c for c in cases}
    manifests = checked_manifests(records, leaf_map, by_id)
    dates = {r["case_id"]: labeled_on(r, fallback) for r in records}
    labels = [lab for m in manifests if by_id[m.case_id].pool == "silver"
              for lab in silver_labels(m, tree, by_id[m.case_id], dates[m.case_id])]  # fmt: skip
    return manifests, labels


# --- files ----------------------------------------------------------------------------------


def write_jsonl(path: Path, objs: Sequence, key: Callable) -> Path:
    """Rewrite `path` with one model per line, sorted by `key`, LF only."""
    lines = sorted((key(o), o.model_dump_json()) for o in objs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(x + "\n" for _, x in lines), encoding="utf-8", newline="\n")
    return path


def _records(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--concept-map", type=Path, required=True)
    ap.add_argument(
        "--generated-on",
        type=date.fromisoformat,
        help="labeled_on for records written before generated_on existed",
    )
    ap.add_argument("--partition", choices=("dev", "holdout"), default="dev",
                    help="dev: train, validation and dev-test (the default)")  # fmt: skip
    a = ap.parse_args()
    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    leaf_map = load_map(json.loads(a.concept_map.read_text(encoding="utf-8")), tree)
    try:
        if a.partition == "holdout":
            if os.environ.get("CLAUDECODE"):  # D-029: a person runs this, in their own terminal
                raise SystemExit("holdout silver labels are written outside Claude Code")
            hold = config.CASES_HOLDOUT_DIR
            ms, labels = build(_records(hold / "generation.jsonl"),
                               case_io.read_cases(case_io.holdout_path()), tree, leaf_map,
                               a.generated_on)  # fmt: skip
            write_jsonl(hold / "manifests.jsonl", ms, lambda m: m.case_id)
            write_jsonl(config.SILVER_HOLDOUT, labels, lambda x: (x.case_id, x.criterion_id))
            print(f"holdout: {len(ms)} manifests, {len(labels)} silver labels")
            return
        all_labels = []
        for p in DEV_PARTITIONS:
            rec_path, case_path = GEN_RECORDS / f"{p}.jsonl", case_io.dev_path(p)
            if not rec_path.exists():
                print(f"{p}: no generation records yet")
                continue
            ms, labels = build(_records(rec_path), case_io.read_cases(case_path), tree,
                               leaf_map, a.generated_on)  # fmt: skip
            write_jsonl(config.MANIFESTS_DIR / f"{p}.jsonl", ms, lambda m: m.case_id)
            all_labels += labels
            print(f"{p}: {len(ms)} manifests, {len(labels)} silver labels")
        write_jsonl(config.SILVER_DEV, all_labels, lambda x: (x.case_id, x.criterion_id))
        print(
            f"{len(all_labels)} silver labels in {config.SILVER_DEV.relative_to(config.REPO_ROOT)}"
        )
    except SilverError as e:
        raise SystemExit("refused:\n" + str(e)) from e


if __name__ == "__main__":
    main()
